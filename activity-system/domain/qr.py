# -*- coding: utf-8 -*-
"""二维码（QR Code Model 2）编码器 —— 纯标准库实现。

设计目标
--------
本系统需要在宣传海报、报名成功凭证、签到大屏上实时输出二维码，而部署环境
要求"零第三方依赖、拷贝即运行"。因此这里按照 ISO/IEC 18004 自行实现了
QR 码的编码流程，只依赖 zlib 与 struct 两个标准库模块。

支持的参数
----------
- 纠错等级：M（约 15% 容错），足以覆盖打印、屏幕显示与手机拍摄场景；
- 编码模式：字节模式（byte mode），内容为 URL 或 UTF-8 文本；
- 版本：1~10（每版最大数据容量 16~216 字节），按内容长度自动选择。

对外接口
--------
>>> matrix = encode("http://127.0.0.1:8000/r/ACT20261209001")   # 二维 0/1 矩阵
>>> svg = to_svg("http://127.0.0.1:8000/r/ACT20261209001")      # 内嵌 SVG
>>> png = to_png_bytes("...")                                   # PNG 字节流
"""

from __future__ import annotations

import struct
import zlib
from functools import lru_cache

# ---------------------------------------------------------------------------
# 1. 常量表（取自 ISO/IEC 18004 附录）
# ---------------------------------------------------------------------------

# 各版本总码字数（数据码字 + 纠错码字）
_TOTAL_CODEWORDS = {
    1: 26, 2: 44, 3: 70, 4: 100, 5: 134,
    6: 172, 7: 196, 8: 242, 9: 292, 10: 346,
}

# 纠错等级 M 的分块结构：版本 -> (每块纠错码字数, [(块数, 每块数据码字数), ...])
_RS_BLOCKS_M = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}

# 各版本末尾的剩余位（remainder bits）
_REMAINDER_BITS = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0}

# 纠错等级 M 的 2 位格式标识
_ECL_M_BITS = 0b00

# 掩码图形（8 种），入参为 (行, 列)
_MASKS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
)

# 对齐图形中心坐标
_ALIGNMENT_CENTERS = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30],
    6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}

MAX_VERSION = max(_RS_BLOCKS_M)


# ---------------------------------------------------------------------------
# 2. GF(256) 运算与 Reed-Solomon 纠错码
# ---------------------------------------------------------------------------

_GF_EXP = [0] * 512
_GF_LOG = [0] * 256


def _init_gf() -> None:
    x = 1
    for i in range(255):
        _GF_EXP[i] = x
        _GF_LOG[x] = i
        x <<= 1
        if x & 0x100:          # 本原多项式 x^8 + x^4 + x^3 + x^2 + 1
            x ^= 0x11D
    for i in range(255, 512):
        _GF_EXP[i] = _GF_EXP[i - 255]


_init_gf()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> list:
    """生成多项式 g(x) = (x-α^0)(x-α^1)...(x-α^(degree-1))。"""
    poly = [1]
    for i in range(degree):
        factor = [1, _GF_EXP[i]]
        result = [0] * (len(poly) + 1)
        for j, a in enumerate(poly):
            for k, b in enumerate(factor):
                result[j + k] ^= _gf_mul(a, b)
        poly = result
    return poly


def _rs_encode(block: list, ec_len: int) -> list:
    """对一个数据块计算 ec_len 个纠错码字。"""
    gen = _rs_generator_poly(ec_len)
    res = list(block) + [0] * ec_len
    for i in range(len(block)):
        coef = res[i]
        if coef:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(block):]


# ---------------------------------------------------------------------------
# 3. 数据码字的构造（模式指示符 + 字符计数 + 数据 + 填充 + 分块交织）
# ---------------------------------------------------------------------------

def _data_capacity(version: int) -> int:
    _, groups = _RS_BLOCKS_M[version]
    return sum(count * length for count, length in groups)


def _pick_version(payload_len: int) -> int:
    for version in range(1, MAX_VERSION + 1):
        count_bits = 16 if version >= 10 else 8
        need_bits = 4 + count_bits + 8 * payload_len
        if need_bits <= _data_capacity(version) * 8:
            return version
    raise ValueError("内容过长：%d 字节超出二维码 L1~L10 的容量上限" % payload_len)


def _bit_stream(payload: bytes, version: int) -> list:
    """按"模式+计数+数据+终止符+填充"的顺序生成完整的比特串。"""
    bits = []

    def push(value: int, length: int) -> None:
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    push(0b0100, 4)                                  # 字节模式
    push(len(payload), 16 if version >= 10 else 8)   # 字符计数
    for byte in payload:
        push(byte, 8)

    capacity_bits = _data_capacity(version) * 8
    push(0, min(4, capacity_bits - len(bits)))       # 终止符
    while len(bits) % 8:                             # 补齐到字节边界
        bits.append(0)

    codewords = [
        int("".join(str(bit) for bit in bits[i:i + 8]), 2)
        for i in range(0, len(bits), 8)
    ]
    pads = (0xEC, 0x11)
    i = 0
    while len(codewords) < _data_capacity(version):   # 交替填充字节
        codewords.append(pads[i % 2])
        i += 1
    return codewords


def _interleave(codewords: list, version: int) -> list:
    """按块分组计算纠错码字，并按标准规定的顺序交织。"""
    ec_len, groups = _RS_BLOCKS_M[version]
    blocks, ec_blocks, index = [], [], 0
    for count, data_len in groups:
        for _ in range(count):
            block = codewords[index:index + data_len]
            index += data_len
            blocks.append(block)
            ec_blocks.append(_rs_encode(block, ec_len))

    result = []
    max_len = max(len(block) for block in blocks)
    for i in range(max_len):                     # 数据码字按列交织
        for block in blocks:
            if i < len(block):
                result.append(block[i])
    for i in range(ec_len):                      # 纠错码字按列交织
        for block in ec_blocks:
            result.append(block[i])
    return result


# ---------------------------------------------------------------------------
# 4. 功能图形、格式信息与版本信息
# ---------------------------------------------------------------------------

def _format_bits(mask: int) -> int:
    """计算 15 位格式信息（BCH(15,5) + 固定掩码 0x5412）。"""
    data = (_ECL_M_BITS << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(version: int) -> int:
    """计算 18 位版本信息（BCH(18,6)），仅版本 7 及以上需要。"""
    rem = version
    for _ in range(12):
        rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
    return (version << 12) | rem


class _Matrix:
    """画布：记录模块颜色与"是否为功能图形"的标记。"""

    def __init__(self, version: int):
        self.version = version
        self.size = version * 4 + 17
        self.modules = [[0] * self.size for _ in range(self.size)]
        self.function = [[False] * self.size for _ in range(self.size)]

    def set(self, row: int, col: int, dark: int) -> None:
        if 0 <= row < self.size and 0 <= col < self.size:
            self.modules[row][col] = 1 if dark else 0
            self.function[row][col] = True

    def draw_finder(self, center_row: int, center_col: int) -> None:
        for dr in range(-4, 5):
            for dc in range(-4, 5):
                dist = max(abs(dr), abs(dc))
                self.set(center_row + dr, center_col + dc,
                         1 if dist not in (2, 4) else 0)

    def draw_alignment(self, center_row: int, center_col: int) -> None:
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                self.set(center_row + dr, center_col + dc,
                         1 if max(abs(dr), abs(dc)) != 1 else 0)

    def draw_function_patterns(self) -> None:
        size = self.size
        # 定时图形（先画，随后由定位图形覆盖交叉处）
        for i in range(size):
            self.set(6, i, 1 if i % 2 == 0 else 0)
            self.set(i, 6, 1 if i % 2 == 0 else 0)
        # 三个定位图形与其分隔符
        self.draw_finder(3, 3)
        self.draw_finder(3, size - 4)
        self.draw_finder(size - 4, 3)
        # 校正图形
        centers = _ALIGNMENT_CENTERS[self.version]
        for i, row in enumerate(centers):
            for j, col in enumerate(centers):
                if (i, j) in ((0, 0), (0, len(centers) - 1), (len(centers) - 1, 0)):
                    continue        # 与定位图形重叠的三个位置跳过
                self.draw_alignment(row, col)
        # 版本信息（版本 7 及以上）
        if self.version >= 7:
            bits = _version_bits(self.version)
            for i in range(18):
                bit = (bits >> i) & 1
                a = size - 11 + i % 3
                b = i // 3
                self.set(b, a, bit)
                self.set(a, b, bit)
        # 预留格式信息区域（先写入掩码 0 的占位值）
        self.draw_format(0, reserve_only=True)

    def draw_format(self, mask: int, reserve_only: bool = False) -> None:
        bits = 0 if reserve_only else _format_bits(mask)
        size = self.size

        def bit(i: int) -> int:
            return (bits >> i) & 1

        for i in range(6):                   # 第一份：列 8，行 0~5
            self.set(i, 8, bit(i))
        self.set(7, 8, bit(6))
        self.set(8, 8, bit(7))
        self.set(8, 7, bit(8))
        for i in range(9, 15):               # 第一份：行 8，列 5~0
            self.set(8, 14 - i, bit(i))
        for i in range(8):                   # 第二份：行 8，列 size-1 ~ size-8
            self.set(8, size - 1 - i, bit(i))
        for i in range(8, 15):               # 第二份：列 8，行 size-7 ~ size-1
            self.set(size - 15 + i, 8, bit(i))
        self.set(size - 8, 8, 1)             # 固定暗模块


# ---------------------------------------------------------------------------
# 5. 数据填充、掩码选择与惩罚分
# ---------------------------------------------------------------------------

def _place_data(matrix: _Matrix, codewords: list) -> None:
    size = matrix.size
    total_bits = len(codewords) * 8
    index = 0
    right = size - 1
    while right >= 1:
        if right == 6:                       # 跳过竖向定时图形所在列
            right = 5
        upward = ((right + 1) & 2) == 0
        for vert in range(size):
            row = size - 1 - vert if upward else vert
            for j in range(2):
                col = right - j
                if matrix.function[row][col] or index >= total_bits:
                    continue
                bit = (codewords[index >> 3] >> (7 - (index & 7))) & 1
                matrix.modules[row][col] = bit
                index += 1
        right -= 2


def _apply_mask(matrix: _Matrix, mask: int) -> _Matrix:
    clone = _Matrix(matrix.version)
    clone.modules = [row[:] for row in matrix.modules]
    clone.function = [row[:] for row in matrix.function]
    fn = _MASKS[mask]
    for row in range(clone.size):
        for col in range(clone.size):
            if not clone.function[row][col] and fn(row, col):
                clone.modules[row][col] ^= 1
    clone.draw_format(mask)
    return clone


def _penalty(matrix: _Matrix) -> int:
    """按 ISO/IEC 18004 的四条规则计算掩码惩罚分，分数越低越好。"""
    size = matrix.size
    modules = matrix.modules
    score = 0

    # 规则 1：同色连续 5 个以上
    for line in list(modules) + [list(col) for col in zip(*modules)]:
        run_color, run_len = line[0], 1
        for value in line[1:]:
            if value == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_color, run_len = value, 1
        if run_len >= 5:
            score += 3 + (run_len - 5)

    # 规则 2：2x2 同色块
    for row in range(size - 1):
        for col in range(size - 1):
            block = {modules[row][col], modules[row][col + 1],
                     modules[row + 1][col], modules[row + 1][col + 1]}
            if len(block) == 1:
                score += 3

    # 规则 3：形似定位图形的 1:1:3:1:1 序列
    patterns = ([1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0], [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1])
    for line in list(modules) + [list(col) for col in zip(*modules)]:
        for i in range(size - 10):
            window = line[i:i + 11]
            if window in patterns:
                score += 40

    # 规则 4：暗模块比例偏离 50%
    dark = sum(sum(row) for row in modules)
    total = size * size
    ratio = abs(dark * 20 - total * 10) // total
    score += ratio * 10
    return score


# ---------------------------------------------------------------------------
# 6. 对外接口
# ---------------------------------------------------------------------------

@lru_cache(maxsize=256)
def encode(text: str) -> tuple:
    """把文本编码为二维码矩阵，返回 (size, 行列表)。"""
    payload = text.encode("utf-8")
    version = _pick_version(len(payload))
    matrix = _Matrix(version)
    matrix.draw_function_patterns()
    codewords = _interleave(_bit_stream(payload, version), version)
    _place_data(matrix, codewords)

    best, best_score = None, None
    for mask in range(8):
        candidate = _apply_mask(matrix, mask)
        score = _penalty(candidate)
        if best_score is None or score < best_score:
            best, best_score = candidate, score
    return best.size, tuple(tuple(row) for row in best.modules)


def quiet_zone_modules() -> int:
    return 4


def to_svg(text: str, module_px: int = 6, dark: str = "#111827",
           light: str = "#FFFFFF", border_modules: int = 4) -> str:
    """输出可直接内嵌到 HTML 的 SVG 文本。"""
    size, rows = encode(text)
    total = size + border_modules * 2
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" shape-rendering="crispEdges" role="img" '
        'aria-label="%s">' % (total * module_px, total * module_px,
                              total, total, "二维码"),
        '<rect width="%d" height="%d" fill="%s"/>' % (total, total, light),
        '<path fill="%s" d="' % dark,
    ]
    for row in range(size):
        col = 0
        while col < size:
            if rows[row][col]:
                start = col
                while col < size and rows[row][col]:
                    col += 1
                parts.append("M%d %dh%dv1h-%dz" % (
                    start + border_modules, row + border_modules, col - start, col - start))
            else:
                col += 1
    parts.append('"/></svg>')
    return "".join(parts)


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def to_png_bytes(text: str, module_px: int = 8, border_modules: int = 4,
                 dark: tuple = (17, 24, 39), light: tuple = (255, 255, 255)) -> bytes:
    """输出 PNG 字节流（8 位真彩色，无外部依赖）。"""
    size, rows = encode(text)
    total_modules = size + border_modules * 2
    width = total_modules * module_px
    raw = bytearray()
    for pixel_row in range(width):
        module_row = pixel_row // module_px - border_modules
        raw.append(0)                                  # 每行的过滤器类型：None
        if module_row < 0 or module_row >= size:
            raw.extend(bytes(light) * width)
            continue
        line = rows[module_row]
        for module_col in range(total_modules):
            if 0 <= module_col - border_modules < size and line[module_col - border_modules]:
                raw.extend(bytes(dark) * module_px)
            else:
                raw.extend(bytes(light) * module_px)

    header = struct.pack(">IIBBBBB", width, width, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + _png_chunk(b"IEND", b""))


if __name__ == "__main__":       # 手工调试：python -m domain.qr "文本" out.png
    import sys

    sample = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/r/ACT20261209001"
    target = sys.argv[2] if len(sys.argv) > 2 else "qr_demo.png"
    with open(target, "wb") as fp:
        fp.write(to_png_bytes(sample))
    print("已生成", target, "内容：", sample)

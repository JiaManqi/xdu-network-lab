# -*- coding: utf-8 -*-
"""二维码编码器自检脚本（开发用，不参与线上运行）。

检查项
------
1. 格式信息 BCH 编码结果与 ISO/IEC 18004 公布的常量一致；
2. 版本信息 BCH 编码结果与公布常量一致；
3. 编码 -> 解码 全流程可还原原始文本；
4. 每个纠错块的 Reed-Solomon 伴随式全为 0（数学意义上证明纠错码字正确）；
5. PNG 输出与矩阵一致（校验自写 PNG 编码器）。

运行：python tools/qr_selftest.py
"""

import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from domain import qr  # noqa: E402

_FAILED = []


def check(name, ok, extra=""):
    print(("  [通过] " if ok else "  [失败] ") + name + ("  " + extra if extra else ""))
    if not ok:
        _FAILED.append(name)


def test_format_bits():
    print("[1] 格式信息 BCH(15,5)")
    expected = {0: 0x5412, 1: 0x5125, 2: 0x5E7C, 3: 0x5B4B}
    for mask, value in expected.items():
        got = qr._format_bits(mask)
        check("掩码 %d 格式信息" % mask, got == value,
              "期望 %05X 实际 %05X" % (value, got))
    print("     其余掩码：" + " ".join("%05X" % qr._format_bits(m) for m in range(8)))


def test_version_bits():
    print("[2] 版本信息 BCH(18,6)")
    expected = {7: 0x07C94, 8: 0x085BC, 9: 0x09A99, 10: 0x0A4D3}
    for version, value in expected.items():
        got = qr._version_bits(version)
        check("版本 %d 版本信息" % version, got == value,
              "期望 %06X 实际 %06X" % (value, got))


def _read_format(rows, size):
    """从矩阵中读出第一份格式信息。"""
    bits = 0
    order = [(i, 8) for i in range(6)] + [(7, 8), (8, 8), (8, 7)] + \
            [(8, 14 - i) for i in range(9, 15)]
    for index, (row, col) in enumerate(order):
        if rows[row][col]:
            bits |= 1 << index
    return bits          # 15 位格式字段：高 5 位为数据，低 10 位为 BCH 校验


def _unmask(rows, size, function, mask):
    fn = qr._MASKS[mask]
    out = [list(r) for r in rows]
    for row in range(size):
        for col in range(size):
            if not function[row][col] and fn(row, col):
                out[row][col] ^= 1
    return out


def _extract_codewords(rows, function, size, total_codewords):
    bits = []
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        upward = ((right + 1) & 2) == 0
        for vert in range(size):
            row = size - 1 - vert if upward else vert
            for j in range(2):
                col = right - j
                if function[row][col]:
                    continue
                bits.append(rows[row][col])
        right -= 2
    codewords = []
    for i in range(total_codewords):
        byte = 0
        for bit in bits[i * 8:(i + 1) * 8]:
            byte = (byte << 1) | bit
        codewords.append(byte)
    return codewords


def _syndrome_zero(block, ec_len):
    """RS 伴随式：S_i = Σ c_j·α^(i·(n-1-j))，全部为 0 说明码字有效。"""
    n = len(block)
    for i in range(ec_len):
        acc = 0
        for j, value in enumerate(block):
            if value == 0:
                continue
            acc ^= qr._GF_EXP[(qr._GF_LOG[value] + i * (n - 1 - j)) % 255]
        if acc != 0:
            return False
    return True


def decode(text):
    """把 encode() 的结果还原为原始文本，并返回解码过程信息。"""
    size, rows = qr.encode(text)
    version = (size - 17) // 4
    format_info = _read_format(rows, size)
    codeword = format_info ^ 0x5412      # 去掉固定掩码，得到 15 位 BCH 码字
    data5 = codeword >> 10               # 高 5 位数据：纠错等级(2) + 掩码(3)
    mask = data5 & 0b111
    data_bits = data5 >> 3

    # 重建功能图形掩码表
    template = qr._Matrix(version)
    template.draw_function_patterns()
    function = template.function

    unmasked = _unmask(rows, size, function, mask)
    total = qr._TOTAL_CODEWORDS[version]
    codewords = _extract_codewords(unmasked, function, size, total)

    ec_len, groups = qr._RS_BLOCKS_M[version]
    data_lens = [length for count, length in groups for _ in range(count)]
    block_count = len(data_lens)

    # 反交织
    blocks = [[] for _ in range(block_count)]
    pos = 0
    for i in range(max(data_lens)):
        for index, length in enumerate(data_lens):
            if i < length:
                blocks[index].append(codewords[pos])
                pos += 1
    ec_blocks = [[] for _ in range(block_count)]
    for i in range(ec_len):
        for index in range(block_count):
            ec_blocks[index].append(codewords[pos])
            pos += 1

    syndromes_ok = all(_syndrome_zero(blocks[i] + ec_blocks[i], ec_len)
                       for i in range(block_count))

    # 解析比特流
    stream = []
    for block in blocks:
        for byte in block:
            for i in range(7, -1, -1):
                stream.append((byte >> i) & 1)

    def take(n):
        value = 0
        for _ in range(n):
            value = (value << 1) | stream.pop(0)
        return value

    mode = take(4)
    length = take(16 if version >= 10 else 8)
    payload = bytes(take(8) for _ in range(length))
    return {
        "version": version, "mask": mask, "ecl_bits": data_bits,
        "text": payload.decode("utf-8"), "syndromes_ok": syndromes_ok,
        "codewords": total, "format_ok": format_info == qr._format_bits(mask),
    }


def test_roundtrip():
    print("[3] 编码->解码 往返测试")
    samples = [
        "http://127.0.0.1:8000/r/ACT20261209001",
        "http://192.168.31.120:8000/s/ACT202612091234?t=8f3a2b1c9d4e",
        "https://mx.example.edu.cn/activity/2026/1209/postgraduate-talk",
        "签到码",
    ]
    for text in samples:
        info = decode(text)
        check("往返：%s" % (text[:42] + ("..." if len(text) > 42 else "")),
              info["text"] == text,
              "版本 V%d 掩码 %d" % (info["version"], info["mask"]))
        check("  格式字段自洽", info["format_ok"])
        check("  RS 伴随式为 0", info["syndromes_ok"])


def test_png():
    print("[4] PNG 输出校验")
    text = "http://127.0.0.1:8000/r/ACT20261209001"
    module_px, border = 4, 4
    data = qr.to_png_bytes(text, module_px=module_px, border_modules=border)
    check("PNG 魔数", data[:8] == b"\x89PNG\r\n\x1a\n")

    pos, width, idat = 8, None, b""
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if tag == b"IHDR":
            width, height, depth, color = struct.unpack(">IIBB", body[:10])
            check("IHDR 尺寸", width == height == (qr.encode(text)[0] + border * 2) * module_px)
        elif tag == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    size, rows = qr.encode(text)
    ok = True
    stride = width * 3 + 1
    for row in range(size):
        for col in range(size):
            x = (col + border) * module_px
            y = (row + border) * module_px
            offset = y * stride + 1 + x * 3
            dark = raw[offset] < 128
            if dark != bool(rows[row][col]):
                ok = False
    check("像素与矩阵逐点一致", ok)


def main():
    test_format_bits()
    test_version_bits()
    test_roundtrip()
    test_png()
    print()
    if _FAILED:
        print("自检失败：%d 项" % len(_FAILED))
        return 1
    print("全部自检通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

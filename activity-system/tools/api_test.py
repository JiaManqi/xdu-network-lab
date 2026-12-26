# -*- coding: utf-8 -*-
"""接口与业务规则自动化测试脚本（开发 / 验收用）。

覆盖：管理员登录、活动查询、报名资格校验（重复报名、格式校验、名额上限）、
动态码签到、定位签到、名单导出与二维码生成。运行前请先启动系统：

    python app.py --no-browser
    python tools/api_test.py            # 默认测试 http://127.0.0.1:8000

脚本会自行解析活动编号对应的内部 ID，因此重复运行不会因为 ID 变化而失败。
"""

import http.cookiejar
import json
import random
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
PASSED, FAILED = [], []
SUFFIX = str(random.randint(10000, 99999))
def make_phone(n):
    return "199" + SUFFIX + "%03d" % n


def client():
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [("User-Agent", "ActivityTest/1.0")]
    return opener


def request(opener, path, data=None, method=None, form=False):
    url = path if path.startswith("http") else BASE + path
    body = None
    headers = {}
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method=method or ("POST" if body else "GET"))
    try:
        with opener.open(req, timeout=15) as response:
            raw, status = response.read(), response.status
    except urllib.error.HTTPError as exc:
        raw, status = exc.read(), exc.code
    if isinstance(raw, bytes) and raw[:1] == b"{":
        return status, json.loads(raw.decode("utf-8")), "json"
    if isinstance(raw, bytes) and raw[:2] == b"PK":
        return status, raw, "zip"
    return status, raw, "html"


def text_of(body) -> str:
    return body.decode("utf-8", "ignore") if isinstance(body, bytes) else str(body)


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print("  [通过] %s %s" % (name, detail))
    else:
        FAILED.append(name)
        print("  [失败] %s %s" % (name, detail))


def activity_id(opener, code):
    status, payload, _ = request(opener, "/api/activities/" + code)
    return payload.get("data", {}).get("id")


def main():
    opener = client()

    print("[1] 页面可访问性")
    for path in ("/", "/admin/login", "/p/ACT20261209001",
                 "/r/ACT20261209001", "/s/ACT20261209001"):
        status, body, kind = request(opener, path)
        check("GET %s" % path, status == 200, "HTTP %d" % status)

    print("[2] 管理员登录")
    status, body, kind = request(opener, "/admin/login?next=/admin",
                                 {"username": "admin", "password": "wrong", "next": "/admin"},
                                 form=True)
    check("错误口令被拒绝", "账号或密码不正确" in text_of(body))
    status, body, kind = request(opener, "/admin/login",
                                 {"username": "admin", "password": "admin123",
                                  "next": "/admin"}, form=True)
    check("正确口令登录成功", status == 200 and "数据看板" in text_of(body), "HTTP %d" % status)
    status, body, kind = request(opener, "/admin/activities")
    check("登录后可访问活动列表", status == 200 and "活动列表" in text_of(body))
    status, body, kind = request(opener, "/admin/activities/1")
    check("活动详情页可访问", status == 200)

    print("[3] 活动状态自动计算")
    status, payload, _ = request(opener, "/api/activities/ACT20261209001")
    check("未开始的活动为“报名中”", payload["data"]["status"] == "registering",
          payload["data"]["status_text"])
    status, payload, _ = request(opener, "/api/activities/ACT20261209006")
    check("结束时间为过去的活动为“已结束”", payload["data"]["status"] == "finished",
          payload["data"]["status_text"])
    status, payload, _ = request(opener, "/api/activities/ACT20261209005")
    check("报名截止已过的活动为“已截止”", payload["data"]["status"] == "closed",
          payload["data"]["status_text"])

    print("[4] 在线报名（活动 ACT20261209001，报名中）")
    phone = make_phone(0)
    status, payload, _ = request(opener, "/api/register", {
        "code": "ACT20261209001", "name": "测试同学", "phone": phone, "college_id": 1})
    check("新用户报名成功", payload.get("code") == 0, payload.get("message", ""))

    status, payload, _ = request(opener, "/api/register", {
        "code": "ACT20261209001", "name": "测试同学", "phone": phone, "college_id": 1})
    check("同一手机号重复报名被拦截", payload.get("code") == "DUPLICATE", payload.get("message", ""))

    status, payload, _ = request(opener, "/api/register", {
        "code": "ACT20261209001", "name": "测试同学", "phone": "12345", "college_id": 1})
    check("手机号格式校验", payload.get("code") == "INVALID_PHONE", payload.get("message", ""))

    status, payload, _ = request(opener, "/api/register", {
        "code": "ACT20261209001", "name": "测", "phone": make_phone(1), "college_id": 1})
    check("姓名长度校验", payload.get("code") == "INVALID_NAME", payload.get("message", ""))

    status, payload, _ = request(opener, "/api/register", {
        "code": "ACT20261209001", "name": "测试同学", "phone": make_phone(2),
        "college_id": 999})
    check("学院必须来自字典", payload.get("code") == "INVALID_COLLEGE", payload.get("message", ""))

    status, payload, _ = request(opener, "/api/register", {
        "code": "ACT20261209004", "name": "测试同学", "phone": make_phone(3),
        "college_id": 1})
    check("未发布活动不可报名", payload.get("code") == "NOT_PUBLISHED", payload.get("message", ""))

    status, payload, _ = request(opener, "/api/register", {
        "code": "ACT20261209005", "name": "测试同学", "phone": make_phone(4),
        "college_id": 1})
    check("报名已截止活动不可报名", payload.get("code") == "REGISTER_CLOSED", payload.get("message", ""))

    # 名额上限：简历门诊（上限 60，已报名 58），连续报名直至满员
    full_code = "ACT20261209003"
    codes = []
    for index in range(6):
        status, payload, _ = request(opener, "/api/register", {
            "code": full_code, "name": "满员测试", "phone": make_phone(10 + index),
            "college_id": 2})
        codes.append(payload.get("code"))
    check("名额满后拒绝报名", "FULL" in codes, "返回序列：%s" % codes)

    print("[5] 动态码签到（活动 ACT20261209009，进行中）")
    board_id = activity_id(opener, "ACT20261209009")
    status, payload, _ = request(opener, "/api/admin/activities/%s/sign-token" % board_id)
    token = payload.get("data", {}).get("token")
    check("签到大屏可申请动态令牌", bool(token), "令牌 %s" % token)

    demo_phone = "19900000001"
    status, payload, _ = request(opener, "/api/checkin", {
        "code": "ACT20261209009", "phone": demo_phone})
    check("缺少动态令牌时拒绝签到", payload.get("code") == "TOKEN_REQUIRED",
          payload.get("message", ""))

    status, payload, _ = request(opener, "/api/checkin", {
        "code": "ACT20261209009", "phone": demo_phone, "token": "invalid-token"})
    check("无效令牌被拒绝", payload.get("code") == "TOKEN_INVALID", payload.get("message", ""))

    status, payload, _ = request(opener, "/api/checkin", {
        "code": "ACT20261209009", "phone": demo_phone, "token": token})
    check("有效令牌签到成功", payload.get("code") == 0, payload.get("message", ""))
    check("返回签到时间", bool(payload.get("data", {}).get("checkin_time")),
          payload.get("data", {}).get("checkin_time", ""))

    status, payload, _ = request(opener, "/api/checkin", {
        "code": "ACT20261209009", "phone": demo_phone, "token": token})
    check("重复签到被拦截", payload.get("code") == "ALREADY_CHECKED", payload.get("message", ""))

    status, payload, _ = request(opener, "/api/checkin", {
        "code": "ACT20261209009", "phone": "19900008888", "token": token})
    check("未报名不能签到", payload.get("code") == "NOT_REGISTERED", payload.get("message", ""))

    print("[6] 定位签到（活动 ACT20261209010，进行中）")
    geo_phone = "19900000002"
    status, payload, _ = request(opener, "/api/checkin", {
        "code": "ACT20261209010", "phone": geo_phone})
    check("缺少定位时提示定位签到", payload.get("code") == "GEO_REQUIRED", payload.get("message", ""))

    status, payload, _ = request(opener, "/api/checkin", {
        "code": "ACT20261209010", "phone": geo_phone, "lat": 34.1379, "lng": 108.9164})
    check("会场范围内签到成功", payload.get("code") == 0,
          "距离 %s 米" % payload.get("data", {}).get("distance"))

    status, payload, _ = request(opener, "/api/checkin", {
        "code": "ACT20261209010", "phone": "19900000003",
        "lat": 34.2000, "lng": 108.9800})
    check("超出签到半径被拒绝", payload.get("code") == "GEO_FAR", payload.get("message", ""))

    print("[7] 名单导出与统计")
    status, payload, kind = request(opener, "/admin/registrations/export?activity_id=%s" % board_id)
    check("导出 xlsx 文件", status == 200 and kind == "zip",
          "%d 字节" % len(payload) if isinstance(payload, bytes) else "")
    status, payload, _ = request(opener, "/api/admin/activities/%s/sign-stats" % board_id)
    stats = payload.get("data", {})
    check("签到统计可查询", status == 200 and stats.get("registered", 0) >= 1,
          "报名 %s / 签到 %s / 签到率 %s%%" % (stats.get("registered"), stats.get("checked"),
                                              stats.get("rate")))
    status, payload, kind = request(opener, "/admin/activities/%s/qr.png?size=6" % board_id)
    check("二维码 PNG 可下载", status == 200 and isinstance(payload, bytes)
          and payload[:4] == b"\x89PNG", "%d 字节" % len(payload or b""))

    print("[8] 权限控制")
    anonymous = client()
    status, body, kind = request(anonymous, "/admin/activities")
    check("未登录访问后台被重定向到登录页", b"\xe7\x99\xbb\xe5\xbd\x95" in body or "登录" in text_of(body))
    status, payload, _ = request(anonymous, "/api/admin/activities/%s/sign-token" % board_id)
    check("未登录访问后台接口返回 401", status == 401, payload.get("message", ""))

    print()
    print("通过 %d 项，失败 %d 项" % (len(PASSED), len(FAILED)))
    if FAILED:
        print("失败用例：%s" % "、".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

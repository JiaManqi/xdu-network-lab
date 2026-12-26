# -*- coding: utf-8 -*-
"""界面截图脚本（开发 / 报告配图用）。

流程：
1. 通过 /demo/login 让浏览器带上管理员会话；
2. 用 Edge 的无头模式依次打开系统页面并保存 PNG；
3. 登录页使用独立的浏览器 profile，避免被已有会话重定向到看板。

前置条件：系统已启动，且服务端设置了 ACTIVITY_DEMO_LOGIN=1。
用法：python tools/make_screenshots.py [输出目录]
"""

import json
import random
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "screenshots"
PROFILE = Path(tempfile.gettempdir()) / "activity-edge-profile"
LOGIN_PROFILE = Path(tempfile.gettempdir()) / "activity-edge-login"


def api(path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(
        BASE + path, data=body,
        headers={"Content-Type": "application/json"} if body else {})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def demo_registration(activity_code):
    """取一条可用于截图展示的报名记录（含报名编号）。"""
    from core.db import get_db
    db = get_db()
    return db.query_one(
        "SELECT r.reg_no, r.phone FROM registrations r JOIN activities a "
        "ON a.id = r.activity_id WHERE a.code = ? AND r.status='valid' "
        "ORDER BY r.id DESC LIMIT 1", (activity_code,))


def ensure_checkin(activity_code, phone):
    """为演示签到结果页准备一条签到记录。"""
    status = api("/api/activities/" + activity_code)
    activity_id = status["data"]["id"]
    token = get_token(activity_id)
    payload = {"code": activity_code, "phone": phone}
    if token:
        payload["token"] = token
    if activity_code.endswith("010"):
        payload.update({"lat": 34.1379, "lng": 108.9164})
    try:
        return api("/api/checkin", payload)
    except Exception as exc:                      # noqa: BLE001
        return {"code": "ERROR", "message": str(exc)}


def get_token(activity_id):
    cookie = login_cookie()
    request = urllib.request.Request(
        BASE + "/api/admin/activities/%d/sign-token" % activity_id,
        headers={"Cookie": cookie})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode())["data"]["token"]
    except Exception:                              # noqa: BLE001
        return ""


def login_cookie():
    opener = urllib.request.build_opener()
    with opener.open(BASE + "/demo/login?next=/admin", timeout=20) as response:
        cookies = response.headers.get_all("Set-Cookie") or []
    return "; ".join(item.split(";")[0] for item in cookies)


def shoot(name, path, width=1440, height=980, profile=None):
    target = SHOTS / name
    command = [
        EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--no-first-run", "--no-default-browser-check",
        "--user-data-dir=%s" % (profile or PROFILE),
        "--window-size=%d,%d" % (width, height),
        "--screenshot=%s" % target,
        BASE + path,
    ]
    subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=90, check=False)
    size = target.stat().st_size if target.exists() else 0
    print("  %-34s %6d 字节  %s" % (name, size, path))
    return target.exists()


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    for folder in (PROFILE, LOGIN_PROFILE):
        if folder.exists():
            subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", str(folder)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 先执行一次演示登录，让浏览器 profile 保存会话 Cookie
    shoot("00-bootstrap.png", "/demo/login?next=/admin", 400, 300)

    # 为结果页准备数据：注册一条新报名 + 完成一次签到
    demo_phone = "136%08d" % random.randint(0, 99999999)
    register_result = api("/api/register", {
        "code": "ACT20261209001", "name": "李思远", "phone": demo_phone, "college_id": 1})
    reg_no = register_result.get("data", {}).get("reg_no", "")
    if not reg_no:            # 已存在同名手机号时，回退到最近一条报名记录
        fallback = demo_registration("ACT20261209001")
        reg_no = fallback["reg_no"] if fallback else ""
        demo_phone = fallback["phone"] if fallback else demo_phone
    ensure_checkin("ACT20261209009", "19900000001")
    checkin_row = demo_registration("ACT20261209009")

    print("开始截图：")
    shoot("01-admin-login.png", "/admin/login", 1440, 900, profile=LOGIN_PROFILE)
    shoot("02-dashboard.png", "/admin", 1440, 1180)
    shoot("03-activities.png", "/admin/activities")
    shoot("04-activity-form.png", "/admin/activities/new", 1440, 1500)
    shoot("05-activity-detail.png", "/admin/activities/1", 1440, 1300)
    shoot("06-poster-manage.png", "/admin/activities/1/poster", 1440, 900)
    shoot("07-registrations.png", "/admin/registrations?activity_id=6", 1440, 1250)
    shoot("08-signboard.png", "/admin/activities/9/signboard", 1600, 900)
    shoot("09-logs.png", "/admin/logs", 1440, 900)
    shoot("10-home.png", "/", 520, 1000)
    shoot("11-poster.png", "/p/ACT20261209001", 520, 1240)
    shoot("12-register.png", "/r/ACT20261209001", 520, 1100)
    if reg_no:
        shoot("13-register-result.png",
              "/r/ACT20261209001/ok?no=%s&phone=%s" % (reg_no, demo_phone), 520, 1100)
    shoot("14-sign.png", "/s/ACT20261209009?t=demo", 520, 1000)
    if checkin_row:
        shoot("15-checkin-result.png",
              "/s/ACT20261209009/ok?no=%s&phone=%s" % (checkin_row["reg_no"],
                                                       checkin_row["phone"]), 520, 1000)
    print("截图已保存到：%s" % SHOTS)
    return 0


if __name__ == "__main__":
    sys.exit(main())

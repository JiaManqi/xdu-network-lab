# -*- coding: utf-8 -*-
"""并发报名测试：验证人数上限在并发下不会被突破。

流程：直接写入一场上限为 5 人的活动 -> 24 个线程同时提交报名 ->
统计成功次数与数据库中的有效报名数，两者都应恰好为 5。

    python tools/concurrency_test.py
"""

import json
import sys
import threading
import urllib.request
from datetime import timedelta
from pathlib import Path

BASE = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import utils                       # noqa: E402
from core.db import get_db                   # noqa: E402
import config                                # noqa: E402

CAPACITY = 5
THREADS = 24


def prepare() -> str:
    db = get_db()
    now = utils.now()
    code = "ACTLOAD" + now.strftime("%H%M%S")
    db.execute(
        """INSERT INTO activities(code, title, type_id, intro, start_time, end_time, location,
               register_deadline, capacity, sign_mode, publish_status, published_at,
               poster_version, created_by, created_at, updated_at)
           VALUES(?,?,?,'并发报名测试活动',?,?,?,?,?,'basic','published',?,1,1,?,?)""",
        (code, "并发报名测试（上限 %d 人）" % CAPACITY, 1,
         (now + timedelta(days=3)).strftime(config.DATETIME_FORMAT if hasattr(
             config, "DATETIME_FORMAT") else "%Y-%m-%d %H:%M"),
         (now + timedelta(days=3, hours=2)).strftime("%Y-%m-%d %H:%M"),
         "测试会场",
         (now + timedelta(days=2)).strftime("%Y-%m-%d %H:%M"),
         CAPACITY, now.strftime("%Y-%m-%d %H:%M"),
         now.strftime("%Y-%m-%d %H:%M"), now.strftime("%Y-%m-%d %H:%M")))
    return code


def register(code: str, index: int, results: list, barrier: threading.Barrier):
    payload = json.dumps({
        "code": code,
        "name": "并发同学%d" % index,
        "phone": "1880000%04d" % index,
        "college_id": 1,
    }).encode()
    request = urllib.request.Request(BASE + "/api/register", data=payload,
                                     headers={"Content-Type": "application/json"})
    barrier.wait()                                  # 尽量让请求同时发出
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode())
    except Exception as exc:                        # noqa: BLE001
        results.append(("ERROR", str(exc)))
        return
    results.append((body.get("code"), body.get("message")))


def main():
    code = prepare()
    results, barrier = [], threading.Barrier(THREADS)
    threads = [threading.Thread(target=register, args=(code, index, results, barrier))
               for index in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    success = sum(1 for item in results if item[0] == 0)
    full = sum(1 for item in results if item[0] == "FULL")
    errors = [item for item in results if item[0] not in (0, "FULL")]
    db = get_db()
    stored = db.scalar("SELECT COUNT(*) FROM registrations r JOIN activities a "
                       "ON a.id=r.activity_id WHERE a.code=? AND r.status='valid'", (code,))

    print("活动编号：%s，人数上限：%d，并发请求：%d" % (code, CAPACITY, THREADS))
    print("报名成功：%d 次；提示“人数已满”：%d 次；其他异常：%d 次"
          % (success, full, len(errors)))
    print("数据库中的有效报名：%s 条" % stored)
    for item in errors[:5]:
        print("  异常样本：", item)
    ok = success == CAPACITY and stored == CAPACITY and not errors
    print("结论：", "通过（未出现超额报名）" if ok else "失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

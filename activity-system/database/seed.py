# -*- coding: utf-8 -*-
"""演示数据初始化：一次运行即可得到可直接演示的数据集。

覆盖场景：报名中（名额充足 / 即将报满）、未发布草稿、已截止、已结束（含签到）、
三种签到方式、多个学院与类型的活动。数据仅在首次运行时写入。
"""

import os
import random
from datetime import timedelta

import config
from core import auth, utils
from core.db import get_db

TYPES = ["讲座", "宣讲会", "就业指导", "其他"]

COLLEGES = [
    "计算机科学与技术学院", "软件学院", "电子工程学院", "通信工程学院",
    "自动化学院", "数学与统计学院", "物理与光电工程学院", "经济与管理学院",
    "外国语学院", "人文学院",
]

SURNAMES = list("王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾")
GIVEN = ["子涵", "雨欣", "浩然", "思远", "嘉怡", "宇轩", "梓萱", "俊杰", "欣怡", "泽宇",
         "明轩", "若曦", "天佑", "佳琪", "书航", "慧敏", "志强", "晓彤", "博文", "雅静",
         "一鸣", "梦琪", "晨曦", "睿哲", "可欣", "文博", "紫涵", "子墨", "雨桐", "皓宇"]


def _now():
    return utils.now()


def _dt(days: int, hour: int, minute: int = 0) -> str:
    value = _now() + timedelta(days=days)
    return value.replace(hour=hour, minute=minute, second=0, microsecond=0).strftime(
        "%Y-%m-%d %H:%M")


def _dt_min(minutes: int) -> str:
    """相对当前时间的偏移，用于构造"正在进行中"的活动，保证签到演示随时可用。"""
    return (_now() + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")


def _random_registrations(db, activity_id: int, count: int, rng: random.Random,
                          cancelled: int = 0):
    colleges = [row["id"] for row in db.query("SELECT id FROM colleges")]
    used_phones = set()
    made = 0
    for index in range(count + cancelled):
        name = rng.choice(SURNAMES) + rng.choice(GIVEN)
        while True:
            phone = rng.choice(["138", "139", "150", "151", "158", "176", "186", "199"]) + \
                "".join(str(rng.randint(0, 9)) for _ in range(8))
            if phone not in used_phones:
                used_phones.add(phone)
                break
        prefix = "BK" + _now().strftime("%Y%m%d")
        last = db.scalar("SELECT reg_no FROM registrations WHERE reg_no LIKE ? "
                         "ORDER BY reg_no DESC LIMIT 1", (prefix + "%",))
        seq = int(last[len(prefix):]) + 1 if last else 1
        reg_no = "%s%04d" % (prefix, seq)
        created = (_now() - timedelta(hours=rng.randint(1, 72))).strftime("%Y-%m-%d %H:%M")
        db.execute(
            "INSERT INTO registrations(activity_id, reg_no, name, phone, college_id, status, "
            "source, created_at) VALUES(?,?,?,?,?,'valid','web',?)",
            (activity_id, reg_no, name, phone, rng.choice(colleges), created))
        made += 1
    return made


def seed(force: bool = False) -> bool:
    db = get_db()
    db.init_schema()
    if not force and db.scalar("SELECT value FROM meta WHERE key='seeded'"):
        return False

    rng = random.Random(20261209)
    if force:
        for table in ("checkins", "registrations", "sign_tokens", "attachments",
                      "operation_logs", "activities", "activity_types", "colleges",
                      "admins", "meta"):
            db.execute("DELETE FROM %s" % table)
        # 重置自增序列，保证重建后的编号从 1 开始，便于演示与文档对照
        try:
            db.execute("DELETE FROM sqlite_sequence")
        except Exception:
            pass

    now = utils.now_str()

    # ---------------------------------------------------------------- 字典
    for index, name in enumerate(TYPES):
        db.execute("INSERT OR IGNORE INTO activity_types(name, sort_no) VALUES(?,?)",
                   (name, index))
    for index, name in enumerate(COLLEGES):
        db.execute("INSERT OR IGNORE INTO colleges(name, sort_no) VALUES(?,?)",
                   (name, index))

    # ---------------------------------------------------------------- 账号
    accounts = [
        ("admin", "admin123", "贾曼琪", "super"),
        ("teacher", "teacher123", "严梦瑶", "admin"),
        ("linlin", "linlin123", "吝佳伊", "admin"),
    ]
    admin_ids = {}
    for username, password, real_name, role in accounts:
        existing = db.query_one("SELECT id FROM admins WHERE username=?", (username,))
        if existing:
            admin_ids[username] = existing["id"]
            continue
        admin_id = db.execute(
            "INSERT INTO admins(username, password_hash, real_name, role, status, created_at) "
            "VALUES(?,?,?,?,1,?)",
            (username, auth.hash_password(password), real_name, role, now))
        admin_ids[username] = admin_id

    type_map = {row["name"]: row["id"] for row in db.query("SELECT * FROM activity_types")}

    # ---------------------------------------------------------------- 活动
    activities = [
        dict(code="ACT20261209001", title="人工智能前沿讲座：大模型时代的程序员",
             type_name="讲座", capacity=120, sign_mode="dynamic",
             start=_dt(1, 19), end=_dt(1, 21), deadline=_dt(1, 17),
             location="图书馆学术报告厅（三楼）", publish="published", regs=68, cancelled=3,
             intro="邀请计算机学院教授与头部企业算法工程师，围绕大模型的技术演进、"
                   "工程实践与职业能力要求展开分享，并留出 30 分钟自由问答。适合各年级同学参加。",
             live_url="https://live.example.edu.cn/room/act001"),
        dict(code="ACT20261209002", title="华为 2027 届校园招聘宣讲会",
             type_name="宣讲会", capacity=200, sign_mode="geo",
             start=_dt(3, 14), end=_dt(3, 16), deadline=_dt(3, 12),
             location="大学生活动中心多功能厅", publish="published", regs=143, cancelled=2,
             intro="面向 2027 届毕业生介绍岗位需求、招聘流程与培养体系，现场接收简历并安排初面。"
                   "请携带纸质简历，签到采用定位签到，需在会场 500 米范围内完成。",
             lat=34.1378, lng=108.9163),
        dict(code="ACT20261209003", title="简历门诊与面试技巧工作坊",
             type_name="就业指导", capacity=60, sign_mode="basic",
             start=_dt(5, 9), end=_dt(5, 11), deadline=_dt(4, 18),
             location="就业指导中心 201", publish="published", regs=58, cancelled=1,
             intro="一对一简历诊断 + 结构化面试模拟，主讲人为学校就业指导中心职业发展咨询师。"
                   "名额有限，报满即止。"),
        dict(code="ACT20261209004", title="研究生支教团招募说明会",
             type_name="宣讲会", capacity=80, sign_mode="basic",
             start=_dt(9, 15), end=_dt(9, 17), deadline=_dt(8, 20),
             location="团委会议室", publish="draft", regs=0, cancelled=0,
             intro="介绍研究生支教团政策、选拔流程与往届队员经历分享。"),
        dict(code="ACT20261209005", title="“挑战杯”课外学术作品竞赛经验分享会",
             type_name="讲座", capacity=100, sign_mode="basic",
             start=_dt(2, 19), end=_dt(2, 20), deadline=_dt(-1, 22),
             location="教三楼 105", publish="published", regs=73, cancelled=0,
             intro="往届国赛获奖团队分享选题、调研与答辩经验，指导教师现场点评。"),
        dict(code="ACT20261209006", title="校园安全知识专题讲座",
             type_name="讲座", capacity=150, sign_mode="basic",
             start=_dt(-1, 14), end=_dt(-1, 16), deadline=_dt(-2, 18),
             location="图书馆学术报告厅（三楼）", publish="published", regs=96, cancelled=2,
             intro="保卫处与属地派出所联合开展防诈骗、消防与应急疏散知识讲座。", checked=72),
        dict(code="ACT20261209007", title="冬日音乐节志愿者招募",
             type_name="其他", capacity=40, sign_mode="basic",
             start=_dt(12, 18), end=_dt(12, 21), deadline=_dt(10, 22),
             location="东区田径场", publish="published", regs=22, cancelled=0,
             intro="招募舞台协助、观众引导、秩序维护志愿者，报名后请留意短信通知。"),
        dict(code="ACT20261209008", title="学术论文写作规范与文献检索讲座",
             type_name="讲座", capacity=90, sign_mode="basic",
             start=_dt(15, 14), end=_dt(15, 16), deadline=_dt(14, 18),
             location="图书馆电子阅览室", publish="draft", regs=0, cancelled=0,
             intro="图书馆信息素养系列培训，讲解文献检索、参考文献格式与学术规范。"),
        # ---- 正在进行中的活动：用于现场演示扫码签到（动态码 / 定位两种方式）----
        dict(code="ACT20261209009", title="“一站式”学生社区文化节开幕式",
             type_name="其他", capacity=150, sign_mode="dynamic",
             start=_dt_min(-20), end=_dt_min(110), deadline=_dt_min(-50),
             location="大学生活动中心广场", publish="published", regs=86, cancelled=1,
             checked=23,
             intro="学生社区文化节开幕式，含社团风采展示、游园打卡与抽奖环节。"
                   "现场采用动态二维码签到，签到大屏每 30 秒刷新一次。"),
        dict(code="ACT20261209010", title="网络安全攻防演练宣讲会（现场签到演示）",
             type_name="宣讲会", capacity=120, sign_mode="geo",
             start=_dt_min(-10), end=_dt_min(80), deadline=_dt_min(-60),
             location="信息楼 A 座 301 报告厅", publish="published", regs=54, cancelled=0,
             checked=12,
             intro="信息中心安全团队介绍校园网络安全防护与攻防演练案例，"
                   "现场采用定位签到，需在报告厅 300 米范围内完成。",
             lat=34.1378, lng=108.9163),
    ]

    activity_ids = {}
    for item in activities:
        existing = db.query_one("SELECT id FROM activities WHERE code=?", (item["code"],))
        if existing:
            activity_ids[item["code"]] = existing["id"]
            continue
        created = (_now() - timedelta(days=rng.randint(1, 12))).strftime("%Y-%m-%d %H:%M")
        activity_id = db.execute(
            """INSERT INTO activities(code, title, type_id, intro, start_time, end_time,
                   location, register_deadline, capacity, live_url, sign_mode, geo_lat, geo_lng,
                   geo_radius, publish_status, published_at, poster_version, poster_updated_at,
                   created_by, created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (item["code"], item["title"], type_map[item["type_name"]], item["intro"],
             item["start"], item["end"], item["location"], item["deadline"],
             item["capacity"], item.get("live_url"), item["sign_mode"],
             item.get("lat"), item.get("lng"), 500 if item["sign_mode"] == "geo" else 500,
             item["publish"],
             created if item["publish"] == "published" else None,
             1 if item["publish"] == "published" else 0,
             created if item["publish"] == "published" else None,
             admin_ids["admin"], created, created))
        activity_ids[item["code"]] = activity_id

        if item["regs"]:
            _random_registrations(db, activity_id, item["regs"], rng,
                                  cancelled=item.get("cancelled", 0))
            db.execute("UPDATE registrations SET status='cancelled', cancelled_at=? "
                       "WHERE id IN (SELECT id FROM registrations WHERE activity_id=? "
                       "ORDER BY id DESC LIMIT ?)",
                       (now, activity_id, item.get("cancelled", 0)))

        if item.get("checked"):
            rows = db.query("SELECT id FROM registrations WHERE activity_id=? AND status='valid' "
                            "ORDER BY id LIMIT ?", (activity_id, item["checked"]))
            end_dt = utils.parse_dt(item["end"])
            live = bool(end_dt and end_dt > _now())
            for offset, row in enumerate(rows):
                if live:                      # 正在进行中的活动：签到时间落在签到时段内
                    checkin_time = (_now() - timedelta(minutes=min(offset, 25))) \
                        .strftime("%Y-%m-%d %H:%M")
                else:                         # 已结束的活动：签到时间落在活动当天
                    checkin_time = (_now() - timedelta(days=1, minutes=90 - offset * 2)) \
                        .strftime("%Y-%m-%d %H:%M")
                db.execute(
                    "INSERT OR IGNORE INTO checkins(registration_id, checkin_time, method) "
                    "VALUES(?,?,?)", (row["id"], checkin_time, item["sign_mode"]))

    # ---------------------------------------------------------------- 固定的演示报名
    # 两场"正在进行中"的活动各写入一个固定手机号，便于现场演示用手机签到
    demo_registrations = [
        ("ACT20261209009", "演示同学", "19900000001", "计算机科学与技术学院"),
        ("ACT20261209010", "演示同学", "19900000002", "软件学院"),
        ("ACT20261209010", "远端同学", "19900000003", "通信工程学院"),
    ]
    for code, name, phone, college in demo_registrations:
        activity_id = activity_ids.get(code)
        if not activity_id:
            continue
        exists = db.query_one("SELECT id FROM registrations WHERE activity_id=? AND phone=?",
                              (activity_id, phone))
        if exists:
            continue
        college_row = db.query_one("SELECT id FROM colleges WHERE name=?", (college,))
        prefix = "BK" + _now().strftime("%Y%m%d")
        last = db.scalar("SELECT reg_no FROM registrations WHERE reg_no LIKE ? "
                         "ORDER BY reg_no DESC LIMIT 1", (prefix + "%",))
        seq = int(last[len(prefix):]) + 1 if last else 1
        db.execute(
            "INSERT INTO registrations(activity_id, reg_no, name, phone, college_id, status, "
            "source, created_at) VALUES(?,?,?,?,?,'valid','web',?)",
            (activity_id, "%s%04d" % (prefix, seq), name, phone,
             college_row["id"] if college_row else 1, now))

    # ---------------------------------------------------------------- 日志
    if not db.query_one("SELECT id FROM operation_logs LIMIT 1"):
        for action, target, detail in (
                ("创建活动", "activity", "人工智能前沿讲座：大模型时代的程序员"),
                ("发布活动", "activity", "人工智能前沿讲座：大模型时代的程序员"),
                ("创建活动", "activity", "华为 2027 届校园招聘宣讲会"),
                ("发布活动", "activity", "华为 2027 届校园招聘宣讲会"),
                ("导出名单", "activity", "校园安全知识专题讲座"),
        ):
            db.execute(
                "INSERT INTO operation_logs(admin_id, action, target_type, target_id, detail, "
                "created_at) VALUES(?,?,?,?,?,?)",
                (admin_ids["admin"], action, target, None, detail, now))

    db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('seeded', ?)", (now,))
    return True


def main():
    created = seed(force="--force" in os.sys.argv)
    print("演示数据初始化完成" if created else "已存在数据，跳过初始化（--force 可重建）")


if __name__ == "__main__":
    main()

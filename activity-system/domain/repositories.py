# -*- coding: utf-8 -*-
"""仓储层：把 SQL 集中在一处，业务层只通过仓储访问数据库。

所有查询均使用参数化占位符，避免 SQL 注入；活动列表等复合查询通过
子查询统计报名与签到人数，保证列表页数据与明细页一致。
"""

import config
from core import utils
from core.db import get_db
from domain.models import (Activity, ActivityType, Admin, Attachment, College,
                           Registration)

_ACTIVITY_SELECT = """
SELECT a.*, t.name AS type_name,
       (SELECT COUNT(*) FROM registrations r
         WHERE r.activity_id = a.id AND r.status = 'valid') AS registered_count,
       (SELECT COUNT(*) FROM checkins c
          JOIN registrations r2 ON r2.id = c.registration_id
         WHERE r2.activity_id = a.id AND r2.status = 'valid') AS checked_count
  FROM activities a
  JOIN activity_types t ON t.id = a.type_id
"""


class ActivityRepository:
    def __init__(self, db=None):
        self.db = db or get_db()

    # ---------------------------------------------------------------- 查询
    def get(self, activity_id: int):
        row = self.db.query_one(_ACTIVITY_SELECT + " WHERE a.id = ? AND a.deleted = 0",
                                (activity_id,))
        return Activity(row) if row else None

    def get_by_code(self, code: str):
        row = self.db.query_one(_ACTIVITY_SELECT + " WHERE a.code = ? AND a.deleted = 0",
                                (code,))
        return Activity(row) if row else None

    def list(self, keyword: str = "", type_id: int = 0, status: str = "",
             start_from: str = "", start_to: str = "", page: int = 1, size: int = 10):
        where = ["a.deleted = 0"]
        args = []
        if keyword:
            where.append("(a.title LIKE ? OR a.location LIKE ?)")
            args.extend(["%" + keyword + "%"] * 2)
        if type_id:
            where.append("a.type_id = ?")
            args.append(type_id)
        if start_from:
            where.append("a.start_time >= ?")
            args.append(start_from + " 00:00")
        if start_to:
            where.append("a.start_time <= ?")
            args.append(start_to + " 23:59")
        current = utils.now_str()
        if status == "draft":
            where.append("a.publish_status = 'draft'")
        elif status == "registering":
            where.append("a.publish_status = 'published' AND a.end_time > ? "
                         "AND a.start_time > ? AND a.register_deadline >= ?")
            args.extend([current, current, current])
        elif status == "closed":
            where.append("a.publish_status = 'published' AND a.end_time > ? "
                         "AND (a.start_time <= ? OR a.register_deadline < ?)")
            args.extend([current, current, current])
        elif status == "finished":
            where.append("a.publish_status = 'published' AND a.end_time <= ?")
            args.append(current)

        clause = " WHERE " + " AND ".join(where)
        total = self.db.scalar("SELECT COUNT(*) FROM activities a" + clause, args, 0)
        rows = self.db.query(
            _ACTIVITY_SELECT + clause + " ORDER BY a.created_at DESC, a.id DESC LIMIT ? OFFSET ?",
            list(args) + [size, (max(page, 1) - 1) * size])
        return [Activity(row) for row in rows], int(total)

    def list_published(self, limit: int = 12):
        rows = self.db.query(
            _ACTIVITY_SELECT + " WHERE a.deleted = 0 AND a.publish_status = 'published' "
            "ORDER BY a.start_time ASC LIMIT ?", (limit,))
        return [Activity(row) for row in rows]

    def count_by_status(self) -> dict:
        current = utils.now_str()
        result = {
            "total": self.db.scalar(
                "SELECT COUNT(*) FROM activities WHERE deleted = 0", (), 0),
            "draft": self.db.scalar(
                "SELECT COUNT(*) FROM activities WHERE deleted = 0 AND publish_status='draft'", (), 0),
            "registering": self.db.scalar(
                "SELECT COUNT(*) FROM activities WHERE deleted = 0 AND publish_status='published' "
                "AND end_time > ? AND start_time > ? AND register_deadline >= ?",
                (current, current, current), 0),
            "closed": self.db.scalar(
                "SELECT COUNT(*) FROM activities WHERE deleted = 0 AND publish_status='published' "
                "AND end_time > ? AND (start_time <= ? OR register_deadline < ?)",
                (current, current, current), 0),
            "finished": self.db.scalar(
                "SELECT COUNT(*) FROM activities WHERE deleted = 0 AND publish_status='published' "
                "AND end_time <= ?", (current,), 0),
        }
        return result

    # ---------------------------------------------------------------- 写入
    def next_code(self) -> str:
        prefix = "ACT" + utils.now().strftime("%Y%m%d")
        value = self.db.scalar(
            "SELECT code FROM activities WHERE code LIKE ? ORDER BY code DESC LIMIT 1",
            (prefix + "%",))
        seq = int(value[len(prefix):]) + 1 if value else 1
        return "%s%03d" % (prefix, seq)

    def create(self, data: dict) -> int:
        now = utils.now_str()
        return self.db.execute(
            """INSERT INTO activities(code, title, type_id, intro, start_time, end_time,
                    location, register_deadline, capacity, live_url, sign_mode,
                    geo_lat, geo_lng, geo_radius, publish_status, published_at,
                    created_by, created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (data["code"], data["title"], data["type_id"], data["intro"],
             data["start_time"], data["end_time"], data["location"],
             data["register_deadline"], data["capacity"], data.get("live_url"),
             data["sign_mode"], data.get("geo_lat"), data.get("geo_lng"),
             data.get("geo_radius") or config.DEFAULT_GEO_RADIUS,
             data.get("publish_status", "draft"),
             now if data.get("publish_status") == "published" else None,
             data["created_by"], now, now))

    def update(self, activity_id: int, data: dict) -> None:
        self.db.execute(
            """UPDATE activities SET title=?, type_id=?, intro=?, start_time=?,
                   end_time=?, location=?, register_deadline=?, capacity=?, live_url=?,
                   sign_mode=?, geo_lat=?, geo_lng=?, geo_radius=?, updated_at=?
               WHERE id=?""",
            (data["title"], data["type_id"], data["intro"], data["start_time"],
             data["end_time"], data["location"], data["register_deadline"],
             data["capacity"], data.get("live_url"), data["sign_mode"],
             data.get("geo_lat"), data.get("geo_lng"),
             data.get("geo_radius") or config.DEFAULT_GEO_RADIUS,
             utils.now_str(), activity_id))

    def publish(self, activity_id: int, poster_version: int) -> None:
        now = utils.now_str()
        self.db.execute(
            "UPDATE activities SET publish_status='published', "
            "published_at=COALESCE(published_at, ?), poster_version=?, "
            "poster_updated_at=?, updated_at=? WHERE id=?",
            (now, poster_version, now, now, activity_id))

    def touch_poster(self, activity_id: int, poster_version: int) -> None:
        now = utils.now_str()
        self.db.execute("UPDATE activities SET poster_version=?, poster_updated_at=?, "
                        "updated_at=? WHERE id=?", (poster_version, now, now, activity_id))

    def soft_delete(self, activity_id: int) -> None:
        self.db.execute("UPDATE activities SET deleted=1, updated_at=? WHERE id=?",
                        (utils.now_str(), activity_id))

    def valid_count(self, activity_id: int) -> int:
        return int(self.db.scalar(
            "SELECT COUNT(*) FROM registrations WHERE activity_id=? AND status='valid'",
            (activity_id,), 0))

    def lock_for_update(self, activity_id: int):
        """在事务中读取活动并加写锁（BEGIN IMMEDIATE 已持锁，这里只做校验）。"""
        return self.get(activity_id)


class RegistrationRepository:
    _SELECT = """
SELECT r.*, c.name AS college_name, a.title AS activity_title, a.code AS activity_code,
       ck.checkin_time AS checkin_time, ck.method AS checkin_method, ck.distance AS distance
  FROM registrations r
  JOIN colleges c ON c.id = r.college_id
  JOIN activities a ON a.id = r.activity_id
  LEFT JOIN checkins ck ON ck.registration_id = r.id
"""

    def __init__(self, db=None):
        self.db = db or get_db()

    def get(self, registration_id: int):
        row = self.db.query_one(self._SELECT + " WHERE r.id = ?", (registration_id,))
        return Registration(row) if row else None

    def get_by_phone(self, activity_id: int, phone: str):
        row = self.db.query_one(self._SELECT +
                                " WHERE r.activity_id=? AND r.phone=? AND r.status='valid'",
                                (activity_id, phone))
        return Registration(row) if row else None

    def next_reg_no(self) -> str:
        prefix = "BK" + utils.now().strftime("%Y%m%d")
        value = self.db.scalar(
            "SELECT reg_no FROM registrations WHERE reg_no LIKE ? ORDER BY reg_no DESC LIMIT 1",
            (prefix + "%",))
        seq = int(value[len(prefix):]) + 1 if value else 1
        return "%s%04d" % (prefix, seq)

    def create(self, activity_id: int, name: str, phone: str, college_id: int,
               source: str = "web", reg_no: str = None) -> int:
        return self.db.execute(
            """INSERT INTO registrations(activity_id, reg_no, name, phone, college_id,
                    status, source, created_at)
               VALUES(?,?,?,?,?,'valid',?,?)""",
            (activity_id, reg_no or self.next_reg_no(), name, phone, college_id,
             source, utils.now_str()))

    def cancel(self, registration_id: int) -> None:
        self.db.execute("UPDATE registrations SET status='cancelled', cancelled_at=? "
                        "WHERE id=? AND status='valid'", (utils.now_str(), registration_id))

    def set_remark(self, registration_id: int, remark: str) -> None:
        self.db.execute("UPDATE registrations SET remark=? WHERE id=?",
                        (remark or None, registration_id))

    def list_by_activity(self, activity_id: int, keyword: str = "", college_id: int = 0,
                         status: str = "", checkin: str = "", page: int = 1, size: int = 10):
        where = ["r.activity_id = ?"]
        args = [activity_id]
        if status:
            where.append("r.status = ?")
            args.append(status)
        if college_id:
            where.append("r.college_id = ?")
            args.append(college_id)
        if keyword:
            where.append("(r.name LIKE ? OR r.phone LIKE ? OR r.reg_no LIKE ?)")
            args.extend(["%" + keyword + "%"] * 3)
        if checkin == "yes":
            where.append("ck.id IS NOT NULL")
        elif checkin == "no":
            where.append("ck.id IS NULL AND r.status = 'valid'")
        clause = " WHERE " + " AND ".join(where)
        total = self.db.scalar(
            "SELECT COUNT(*) FROM registrations r LEFT JOIN checkins ck "
            "ON ck.registration_id = r.id" + clause, args, 0)
        rows = self.db.query(self._SELECT + clause +
                             " ORDER BY r.created_at DESC, r.id DESC LIMIT ? OFFSET ?",
                             list(args) + [size, (max(page, 1) - 1) * size])
        return [Registration(row) for row in rows], int(total)

    def export_rows(self, activity_id: int, status: str = "", college_id: int = 0,
                    keyword: str = "") -> list:
        where = ["r.activity_id = ?"]
        args = [activity_id]
        if status:
            where.append("r.status = ?")
            args.append(status)
        if college_id:
            where.append("r.college_id = ?")
            args.append(college_id)
        if keyword:
            where.append("(r.name LIKE ? OR r.phone LIKE ? OR r.reg_no LIKE ?)")
            args.extend(["%" + keyword + "%"] * 3)
        rows = self.db.query(self._SELECT + " WHERE " + " AND ".join(where) +
                             " ORDER BY r.created_at ASC", args)
        return [Registration(row) for row in rows]

    def count_valid(self, activity_id: int) -> int:
        return int(self.db.scalar(
            "SELECT COUNT(*) FROM registrations WHERE activity_id=? AND status='valid'",
            (activity_id,), 0))

    def count_all(self, activity_id: int) -> int:
        return int(self.db.scalar(
            "SELECT COUNT(*) FROM registrations WHERE activity_id=?", (activity_id,), 0))

    def recent(self, limit: int = 6) -> list:
        rows = self.db.query(self._SELECT + " ORDER BY r.created_at DESC LIMIT ?", (limit,))
        return [Registration(row) for row in rows]


class CheckinRepository:
    def __init__(self, db=None):
        self.db = db or get_db()

    def get_by_registration(self, registration_id: int):
        return self.db.query_one("SELECT * FROM checkins WHERE registration_id=?",
                                 (registration_id,))

    def create(self, registration_id: int, method: str, lat=None, lng=None,
               distance=None) -> int:
        return self.db.execute(
            "INSERT INTO checkins(registration_id, checkin_time, method, lat, lng, distance) "
            "VALUES(?,?,?,?,?,?)",
            (registration_id, utils.now_str(), method, lat, lng, distance))

    def count(self, activity_id: int) -> int:
        return int(self.db.scalar(
            "SELECT COUNT(*) FROM checkins c JOIN registrations r ON r.id=c.registration_id "
            "WHERE r.activity_id=? AND r.status='valid'", (activity_id,), 0))

    def recent(self, activity_id: int, limit: int = 8) -> list:
        return self.db.query(
            "SELECT r.name, r.phone, c.checkin_time, c.method, c.distance "
            "FROM checkins c JOIN registrations r ON r.id=c.registration_id "
            "WHERE r.activity_id=? ORDER BY c.checkin_time DESC LIMIT ?",
            (activity_id, limit))


class SignTokenRepository:
    def __init__(self, db=None):
        self.db = db or get_db()

    def create(self, activity_id: int, token: str, issued_at: str, expires_at: str) -> int:
        return self.db.execute(
            "INSERT INTO sign_tokens(activity_id, token, issued_at, expires_at) VALUES(?,?,?,?)",
            (activity_id, token, issued_at, expires_at))

    def find(self, activity_id: int, token: str):
        return self.db.query_one(
            "SELECT * FROM sign_tokens WHERE activity_id=? AND token=?", (activity_id, token))

    def purge(self, keep_seconds: int = 600) -> None:
        self.db.execute("DELETE FROM sign_tokens WHERE expires_at < ?",
                        (utils.now().strftime("%Y-%m-%d %H:%M:%S"),))


class LookupRepository:
    def __init__(self, db=None):
        self.db = db or get_db()

    def colleges(self) -> list:
        return [College(row) for row in
                self.db.query("SELECT * FROM colleges ORDER BY sort_no, id")]

    def activity_types(self) -> list:
        return [ActivityType(row) for row in
                self.db.query("SELECT * FROM activity_types ORDER BY sort_no, id")]

    def college_map(self) -> dict:
        return {item.id: item.name for item in self.colleges()}

    def type_map(self) -> dict:
        return {item.id: item.name for item in self.activity_types()}


class AdminRepository:
    def __init__(self, db=None):
        self.db = db or get_db()

    def get_by_username(self, username: str):
        row = self.db.query_one("SELECT * FROM admins WHERE username=?", (username,))
        return Admin(row) if row else None

    def get(self, admin_id: int):
        row = self.db.query_one("SELECT * FROM admins WHERE id=?", (admin_id,))
        return Admin(row) if row else None


class AttachmentRepository:
    def __init__(self, db=None):
        self.db = db or get_db()

    def create(self, activity_id: int, filename: str, stored_name: str, size: int) -> int:
        return self.db.execute(
            "INSERT INTO attachments(activity_id, filename, stored_name, size, uploaded_at) "
            "VALUES(?,?,?,?,?)",
            (activity_id, filename, stored_name, size, utils.now_str()))

    def list_by_activity(self, activity_id: int) -> list:
        return [Attachment(row) for row in self.db.query(
            "SELECT * FROM attachments WHERE activity_id=? ORDER BY id", (activity_id,))]

    def get(self, attachment_id: int):
        row = self.db.query_one("SELECT * FROM attachments WHERE id=?", (attachment_id,))
        return Attachment(row) if row else None


class LogRepository:
    def __init__(self, db=None):
        self.db = db or get_db()

    def write(self, admin_id: int, action: str, target_type: str,
              target_id=None, detail: str = "") -> None:
        self.db.execute(
            "INSERT INTO operation_logs(admin_id, action, target_type, target_id, detail, "
            "created_at) VALUES(?,?,?,?,?,?)",
            (admin_id, action, target_type, str(target_id) if target_id else None,
             detail, utils.now_str()))

    def list(self, limit: int = 100) -> list:
        return self.db.query(
            "SELECT l.*, a.real_name AS admin_name FROM operation_logs l "
            "LEFT JOIN admins a ON a.id = l.admin_id ORDER BY l.id DESC LIMIT ?", (limit,))

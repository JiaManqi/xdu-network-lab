# -*- coding: utf-8 -*-
"""报名服务：在线报名、取消报名、备注与名单导出。

报名是本系统并发压力最大、规则最集中的环节。为保证"人数上限"与
"同一人不可重复报名"在并发下依然成立，报名流程放在一个 BEGIN IMMEDIATE
事务中：先取写锁，再重新读取活动与已报名人数，校验通过后插入记录。
数据库层另有"活动编号 + 手机号"的部分唯一索引作为最后一道防线。
"""

import sqlite3

from core import utils
from core.db import get_db
from domain.errors import BizError
from domain.repositories import (ActivityRepository, CheckinRepository,
                                 LookupRepository, LogRepository,
                                 RegistrationRepository)


class RegistrationService:
    def __init__(self, db=None):
        self.db = db or get_db()
        self.activities = ActivityRepository(self.db)
        self.registrations = RegistrationRepository(self.db)
        self.checkins = CheckinRepository(self.db)
        self.lookups = LookupRepository(self.db)
        self.logs = LogRepository(self.db)

    # ---------------------------------------------------------------- 报名
    def register(self, code: str, name: str, phone: str, college_id,
                 source: str = "web") -> dict:
        name = (name or "").strip()
        phone = (phone or "").strip()
        college_id = utils.safe_int(college_id)

        # 先做纯格式校验，避免无效请求进入写事务
        if not utils.is_valid_name(name):
            raise BizError("INVALID_NAME", "姓名需为 2~20 个字符")
        if not utils.is_valid_phone(phone):
            raise BizError("INVALID_PHONE", "请输入 11 位有效手机号（以 1 开头）")
        college_map = self.lookups.college_map()
        if college_id not in college_map:
            raise BizError("INVALID_COLLEGE", "请选择所在学院")

        database = self.db
        with database.transaction():
            activity = self.activities.get_by_code(code)
            if not activity:
                raise BizError("ACTIVITY_NOT_FOUND", "活动不存在或已下线", status=404)
            if activity.publish_status != "published":
                raise BizError("NOT_PUBLISHED", "活动尚未发布，暂不能报名")
            current = utils.now()
            if activity.start and current >= activity.start:
                raise BizError("REGISTER_CLOSED", "活动已开始，报名通道已关闭")
            if activity.deadline and current > activity.deadline:
                raise BizError("REGISTER_CLOSED", "报名已截止，无法报名")

            existing = self.registrations.get_by_phone(activity.id, phone)
            if existing:
                raise BizError("DUPLICATE", "该手机号已报名本活动",
                               extra={"reg_no": existing.reg_no})

            registered = self.registrations.count_valid(activity.id)
            if registered >= activity.capacity:
                raise BizError("FULL", "报名人数已达上限（%d 人）" % activity.capacity)

            try:
                reg_no = self.registrations.next_reg_no()
                registration_id = self.registrations.create(
                    activity.id, name, phone, college_id, source=source, reg_no=reg_no)
            except sqlite3.IntegrityError as exc:      # 唯一索引兜底
                if "phone" in str(exc) or "reg_no" in str(exc):
                    raise BizError("DUPLICATE", "该手机号已报名本活动")
                raise
        return {
            "registration_id": registration_id,
            "reg_no": reg_no,
            "activity": activity,
            "registered_count": registered + 1,
        }

    # ---------------------------------------------------------------- 取消
    def cancel(self, registration_id: int, admin_id: int = None,
               reason: str = "") -> dict:
        registration = self.registrations.get(registration_id)
        if not registration:
            raise BizError("REGISTRATION_NOT_FOUND", "报名记录不存在", status=404)
        if registration.status != "valid":
            raise BizError("ALREADY_CANCELLED", "该报名已取消，无需重复操作")
        self.registrations.cancel(registration_id)
        if admin_id:
            self.logs.write(admin_id, "取消报名", "registration", registration_id,
                            "%s %s" % (registration.name, reason or ""))
        return {"activity_id": registration.activity_id}

    def set_remark(self, registration_id: int, remark: str, admin_id: int) -> None:
        registration = self.registrations.get(registration_id)
        if not registration:
            raise BizError("REGISTRATION_NOT_FOUND", "报名记录不存在", status=404)
        self.registrations.set_remark(registration_id, remark[:200])
        self.logs.write(admin_id, "报名备注", "registration", registration_id, remark[:200])

    # ---------------------------------------------------------------- 查询
    def page(self, activity_id: int, keyword: str = "", college_id: int = 0,
             status: str = "", checkin: str = "", page: int = 1, size: int = 10):
        return self.registrations.list_by_activity(activity_id, keyword, college_id,
                                                   status, checkin, page, size)

    def export(self, activity_id: int, keyword: str = "", college_id: int = 0,
               status: str = "") -> list:
        return self.registrations.export_rows(activity_id, status, college_id, keyword)

    # ---------------------------------------------------------------- 统计
    def statistics(self, activity, keyword: str = "", college_id: int = 0,
                   status: str = "", checkin: str = "") -> dict:
        total = self.registrations.count_all(activity.id)
        valid = self.registrations.count_valid(activity.id)
        checked = self.checkins.count(activity.id)
        by_college = self.db.query(
            "SELECT c.name, COUNT(*) AS total FROM registrations r "
            "JOIN colleges c ON c.id=r.college_id WHERE r.activity_id=? AND r.status='valid' "
            "GROUP BY c.id ORDER BY total DESC", (activity.id,))
        return {
            "total": total,
            "valid": valid,
            "cancelled": total - valid,
            "checked": checked,
            "unchecked": max(0, valid - checked),
            "capacity": activity.capacity,
            "checkin_rate": int(round(checked * 100.0 / valid)) if valid else 0,
            "by_college": by_college,
        }

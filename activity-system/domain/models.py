# -*- coding: utf-8 -*-
"""领域模型：把数据库行对象转换为带业务语义的对象。

活动状态、名额进度、签到窗口等派生属性由模型计算，确保页面、接口与
统计逻辑对同一概念给出完全一致的判断。
"""

from datetime import timedelta

import config
from core import utils

STATUS_TEXT = {
    "draft": "未发布",
    "registering": "报名中",
    "closed": "已截止",
    "finished": "已结束",
}
STATUS_STYLE = {
    "draft": "gray",
    "registering": "green",
    "closed": "orange",
    "finished": "dark",
}
REG_STATUS_TEXT = {"valid": "有效", "cancelled": "已取消"}
SIGN_MODE_TEXT = {
    "basic": "基础签到",
    "geo": "定位签到",
    "dynamic": "动态码签到",
}
SIGN_METHOD_TEXT = {
    "basic": "扫码签到",
    "geo": "定位签到",
    "dynamic": "动态码签到",
}


class Activity:
    def __init__(self, row: dict):
        self._row = dict(row)
        for key, value in row.items():
            setattr(self, key, value)
        # 关联查询补充的字段可能不存在，统一给默认值
        for key in ("type_name", "registered_count", "checked_count"):
            setattr(self, key, row.get(key))
        self.registered_count = int(row.get("registered_count") or 0)
        self.checked_count = int(row.get("checked_count") or 0)
        self.capacity = int(self.capacity or 0)

    # ---------------------------------------------------------------- 状态
    @property
    def start(self):
        return utils.parse_dt(self.start_time)

    @property
    def end(self):
        return utils.parse_dt(self.end_time)

    @property
    def deadline(self):
        return utils.parse_dt(self.register_deadline)

    @property
    def status(self) -> str:
        if self.publish_status != "published" or self.deleted:
            return "draft"
        current = utils.now()
        if self.end and current >= self.end:
            return "finished"
        if self.start and current >= self.start:
            return "closed"
        if self.deadline and current > self.deadline:
            return "closed"
        return "registering"

    @property
    def status_text(self) -> str:
        return STATUS_TEXT[self.status]

    @property
    def status_style(self) -> str:
        return STATUS_STYLE[self.status]

    @property
    def can_register(self) -> bool:
        if self.status != "registering":
            return False
        return self.remaining > 0

    @property
    def register_hint(self) -> str:
        if self.status == "draft":
            return "活动尚未发布"
        if self.status == "finished":
            return "活动已结束"
        if self.status == "closed":
            return "报名已截止"
        if self.remaining <= 0:
            return "报名人数已满"
        return ""

    # ---------------------------------------------------------------- 名额
    @property
    def remaining(self) -> int:
        return max(0, self.capacity - self.registered_count)

    @property
    def full_percent(self) -> int:
        if not self.capacity:
            return 0
        return min(100, int(round(self.registered_count * 100.0 / self.capacity)))

    @property
    def checkin_percent(self) -> int:
        if not self.registered_count:
            return 0
        return min(100, int(round(self.checked_count * 100.0 / self.registered_count)))

    # ---------------------------------------------------------------- 展示
    @property
    def time_text(self) -> str:
        return utils.split_period(self.start_time, self.end_time)

    @property
    def sign_mode_text(self) -> str:
        return SIGN_MODE_TEXT.get(self.sign_mode, self.sign_mode)

    @property
    def has_geo(self) -> bool:
        return self.geo_lat is not None and self.geo_lng is not None

    @property
    def intro_short(self) -> str:
        text = (self.intro or "").strip().replace("\n", " ")
        return text if len(text) <= 110 else text[:110] + "…"

    # ---------------------------------------------------------------- 签到窗
    @property
    def sign_window(self):
        start = (self.start or utils.now()) - timedelta(minutes=config.SIGN_WINDOW_BEFORE_MIN)
        end = (self.end or utils.now()) + timedelta(minutes=config.SIGN_WINDOW_AFTER_MIN)
        return start, end

    @property
    def sign_state(self) -> str:
        """open / waiting / closed，用于参与端提示。"""
        start, end = self.sign_window
        current = utils.now()
        if current < start:
            return "waiting"
        if current > end:
            return "closed"
        return "open"

    @property
    def sign_window_text(self) -> str:
        start, end = self.sign_window
        return "%s ~ %s" % (start.strftime("%m-%d %H:%M"), end.strftime("%m-%d %H:%M"))

    def register_url(self, base_url: str) -> str:
        return "%s/r/%s" % (base_url.rstrip("/"), self.code)

    def sign_url(self, base_url: str, token: str = None) -> str:
        url = "%s/s/%s" % (base_url.rstrip("/"), self.code)
        return url + ("?t=" + token if token else "")

    def poster_url(self, base_url: str) -> str:
        return "%s/p/%s" % (base_url.rstrip("/"), self.code)


class Registration:
    def __init__(self, row: dict):
        self._row = dict(row)
        for key, value in row.items():
            setattr(self, key, value)
        self.college_name = row.get("college_name", "")
        self.activity_title = row.get("activity_title", "")
        self.activity_code = row.get("activity_code", "")
        self.checkin_time = row.get("checkin_time")
        self.checkin_method = row.get("checkin_method")
        self.distance = row.get("distance")

    @property
    def status_text(self) -> str:
        return REG_STATUS_TEXT.get(self.status, self.status)

    @property
    def masked_phone(self) -> str:
        return utils.mask_phone(self.phone)

    @property
    def checked(self) -> bool:
        return bool(self.checkin_time)

    @property
    def created_text(self) -> str:
        return utils.fmt_dt(self.created_at)

    @property
    def checkin_text(self) -> str:
        return utils.fmt_dt(self.checkin_time) if self.checkin_time else ""

    @property
    def checkin_method_text(self) -> str:
        return SIGN_METHOD_TEXT.get(self.checkin_method, "扫码签到") if self.checkin_time else ""


class Admin:
    def __init__(self, row: dict):
        self._row = dict(row)
        for key, value in row.items():
            setattr(self, key, value)

    @property
    def role_text(self) -> str:
        return "超级管理员" if self.role == "super" else "活动管理员"


class College:
    def __init__(self, row: dict):
        self.id = row["id"]
        self.name = row["name"]


class ActivityType:
    def __init__(self, row: dict):
        self.id = row["id"]
        self.name = row["name"]


class Attachment:
    def __init__(self, row: dict):
        self.id = row["id"]
        self.activity_id = row["activity_id"]
        self.filename = row["filename"]
        self.stored_name = row["stored_name"]
        self.size = row["size"]
        self.uploaded_at = row["uploaded_at"]

    @property
    def size_text(self) -> str:
        return utils.humanize_size(self.size)

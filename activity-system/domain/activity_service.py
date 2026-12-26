# -*- coding: utf-8 -*-
"""活动管理服务：创建、编辑、删除、发布与宣传页生成。

所有写操作都经过统一的字段校验（validate），保证前端提示与后端规则一致；
编辑活动时若人数上限小于当前有效报名人数则拒绝保存，避免"超额"数据出现。
"""

import os
import secrets

import config
from core import utils
from core.db import get_db
from domain.errors import BizError
from domain.repositories import (ActivityRepository, AttachmentRepository,
                                 LogRepository)


class ActivityService:
    def __init__(self, db=None):
        self.db = db or get_db()
        self.activities = ActivityRepository(self.db)
        self.attachments = AttachmentRepository(self.db)
        self.logs = LogRepository(self.db)

    # ---------------------------------------------------------------- 校验
    def validate(self, form: dict, current_id: int = None) -> dict:
        errors = []
        title = (form.get("title") or "").strip()
        if not (2 <= len(title) <= 80):
            errors.append("活动名称需为 2~80 个字符")

        type_id = utils.safe_int(form.get("type_id"))
        if not type_id:
            errors.append("请选择活动类型")

        intro = (form.get("intro") or "").strip()
        if len(intro) > 2000:
            errors.append("活动简介不能超过 2000 字")

        start_time = utils.parse_dt(form.get("start_time"))
        end_time = utils.parse_dt(form.get("end_time"))
        deadline = utils.parse_dt(form.get("register_deadline"))
        if not start_time:
            errors.append("请填写活动开始时间")
        if not end_time:
            errors.append("请填写活动结束时间")
        if start_time and end_time and end_time <= start_time:
            errors.append("活动结束时间必须晚于开始时间")
        if not deadline:
            errors.append("请填写报名截止时间")
        if deadline and start_time and deadline > start_time:
            errors.append("报名截止时间不得晚于活动开始时间")

        location = (form.get("location") or "").strip()
        if not (2 <= len(location) <= 60):
            errors.append("请填写活动地点（2~60 个字符）")

        capacity = utils.safe_int(form.get("capacity"), 0)
        if capacity <= 0:
            errors.append("人数上限必须为正整数")
        elif capacity > 5000:
            errors.append("人数上限不能超过 5000")
        elif current_id:
            registered = self.activities.valid_count(current_id)
            if capacity < registered:
                errors.append("人数上限不能小于当前有效报名人数（%d 人）" % registered)

        live_url = (form.get("live_url") or "").strip()
        if live_url and not utils.is_valid_url(live_url):
            errors.append("直播链接必须以 http:// 或 https:// 开头")

        sign_mode = (form.get("sign_mode") or "basic").strip()
        if sign_mode not in ("basic", "geo", "dynamic"):
            errors.append("签到方式不合法")

        geo_lat = form.get("geo_lat") or ""
        geo_lng = form.get("geo_lng") or ""
        geo_radius = utils.safe_int(form.get("geo_radius"), config.DEFAULT_GEO_RADIUS)
        lat_value = lng_value = None
        if sign_mode == "geo":
            try:
                lat_value = float(geo_lat)
                lng_value = float(geo_lng)
            except (TypeError, ValueError):
                errors.append("定位签到需要设置会场坐标，请点击“使用当前位置”或在地图上选点")
            else:
                if not (-90 <= lat_value <= 90) or not (-180 <= lng_value <= 180):
                    errors.append("会场坐标超出合法范围")
            if not (30 <= geo_radius <= 5000):
                errors.append("签到半径需在 30~5000 米之间")

        if errors:
            raise BizError("VALIDATION_FAILED", "；".join(errors),
                           extra={"errors": errors})

        return {
            "title": title,
            "type_id": type_id,
            "intro": intro,
            "start_time": utils.to_str(start_time),
            "end_time": utils.to_str(end_time),
            "register_deadline": utils.to_str(deadline),
            "location": location,
            "capacity": capacity,
            "live_url": live_url or None,
            "sign_mode": sign_mode,
            "geo_lat": lat_value,
            "geo_lng": lng_value,
            "geo_radius": geo_radius if sign_mode == "geo" else config.DEFAULT_GEO_RADIUS,
        }

    # ---------------------------------------------------------------- 写操作
    def create(self, form: dict, admin_id: int):
        data = self.validate(form)
        data["code"] = self.activities.next_code()
        data["created_by"] = admin_id
        if (form.get("action") or "") == "publish":
            data["publish_status"] = "published"
        activity_id = self.activities.create(data)
        self.logs.write(admin_id, "创建活动", "activity", activity_id, data["title"])
        return self.activities.get(activity_id)

    def update(self, activity_id: int, form: dict, admin_id: int):
        activity = self.activities.get(activity_id)
        if not activity:
            raise BizError("ACTIVITY_NOT_FOUND", "活动不存在或已被删除", status=404)
        data = self.validate(form, current_id=activity_id)
        self.activities.update(activity_id, data)
        # 活动信息变更后宣传页需要重新生成（海报版本号 +1），报名数据保持不变
        if activity.poster_version:
            self.activities.touch_poster(activity_id, activity.poster_version + 1)
        self.logs.write(admin_id, "编辑活动", "activity", activity_id, data["title"])
        return self.activities.get(activity_id)

    def publish(self, activity_id: int, admin_id: int):
        activity = self.activities.get(activity_id)
        if not activity:
            raise BizError("ACTIVITY_NOT_FOUND", "活动不存在或已被删除", status=404)
        if not activity.intro or not activity.location:
            raise BizError("INCOMPLETE", "请先完善活动简介与地点后再发布")
        self.activities.publish(activity_id, activity.poster_version or 1)
        self.logs.write(admin_id, "发布活动", "activity", activity_id, activity.title)
        return self.activities.get(activity_id)

    def regenerate_poster(self, activity_id: int, admin_id: int):
        activity = self.activities.get(activity_id)
        if not activity:
            raise BizError("ACTIVITY_NOT_FOUND", "活动不存在或已被删除", status=404)
        self.activities.touch_poster(activity_id, (activity.poster_version or 0) + 1)
        self.logs.write(admin_id, "重新生成宣传页", "activity", activity_id, activity.title)
        return self.activities.get(activity_id)

    def delete(self, activity_id: int, admin_id: int):
        activity = self.activities.get(activity_id)
        if not activity:
            raise BizError("ACTIVITY_NOT_FOUND", "活动不存在或已被删除", status=404)
        self.activities.soft_delete(activity_id)
        self.logs.write(admin_id, "删除活动", "activity", activity_id,
                        "%s（保留报名记录 %d 条）" % (activity.title, activity.registered_count))
        return activity

    # ---------------------------------------------------------------- 附件
    def save_attachment(self, activity_id: int, upload) -> int:
        if upload.size > config.MAX_UPLOAD_SIZE:
            raise BizError("FILE_TOO_LARGE", "附件不能超过 10 MB")
        ext = os.path.splitext(upload.filename)[1].lower()
        if ext not in (".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx",
                       ".zip", ".rar", ".txt", ".png", ".jpg", ".jpeg"):
            raise BizError("FILE_TYPE", "不支持的附件类型：%s" % ext)
        os.makedirs(config.UPLOAD_DIR, exist_ok=True)
        stored_name = "%s%s" % (secrets.token_hex(8), ext)
        path = os.path.join(config.UPLOAD_DIR, stored_name)
        with open(path, "wb") as fp:
            fp.write(upload.content)
        return self.attachments.create(activity_id, upload.filename, stored_name, upload.size)

# -*- coding: utf-8 -*-
"""签到服务：动态令牌签发、签到校验与实时统计。

三种签到方式：
- basic   基础签到：扫码进入签到页，输入报名手机号即可；
- geo     定位签到：在基础签到之上校验参与人位置与会场的距离；
- dynamic 动态码签到：签到大屏每 30 秒申请一次一次性令牌，二维码随之刷新，
          截图转发即失效，从机制上防止远程代签。
"""

import secrets
from datetime import timedelta

import config
from core import utils
from core.db import get_db
from domain.errors import BizError
from domain.repositories import (ActivityRepository, CheckinRepository,
                                 RegistrationRepository, SignTokenRepository)


class CheckinService:
    def __init__(self, db=None):
        self.db = db or get_db()
        self.activities = ActivityRepository(self.db)
        self.registrations = RegistrationRepository(self.db)
        self.checkins = CheckinRepository(self.db)
        self.tokens = SignTokenRepository(self.db)

    # ---------------------------------------------------------------- 令牌
    def issue_token(self, activity) -> dict:
        """签到大屏调用：签发 30 秒有效的一次性令牌。"""
        self.tokens.purge()
        token = secrets.token_urlsafe(12)
        issued = utils.now()
        expires = issued + timedelta(seconds=config.DYNAMIC_TOKEN_TTL)
        self.tokens.create(activity.id, token, issued.strftime("%Y-%m-%d %H:%M:%S"),
                           expires.strftime("%Y-%m-%d %H:%M:%S"))
        return {
            "token": token,
            "expires_in": config.DYNAMIC_TOKEN_TTL,
            "expires_at": expires.strftime("%H:%M:%S"),
        }

    def verify_token(self, activity, token: str) -> None:
        if not token:
            raise BizError("TOKEN_REQUIRED", "请扫描签到大屏上最新的二维码")
        record = self.tokens.find(activity.id, token)
        if not record:
            raise BizError("TOKEN_INVALID", "签到二维码无效，请重新扫描大屏上的二维码")
        expires = utils.parse_dt(record["expires_at"])
        if not expires or utils.now() > expires:
            raise BizError("TOKEN_EXPIRED", "签到二维码已过期（每 30 秒刷新一次），请重新扫描")

    # ---------------------------------------------------------------- 签到
    def checkin(self, code: str, phone: str, token: str = None,
                lat=None, lng=None) -> dict:
        phone = (phone or "").strip()
        if not utils.is_valid_phone(phone):
            raise BizError("INVALID_PHONE", "请输入报名时使用的 11 位手机号")

        with self.db.transaction():
            activity = self.activities.get_by_code(code)
            if not activity:
                raise BizError("ACTIVITY_NOT_FOUND", "活动不存在或已下线", status=404)
            if activity.publish_status != "published":
                raise BizError("NOT_PUBLISHED", "活动尚未发布，无法签到")

            state = activity.sign_state
            if state == "waiting":
                raise BizError("SIGN_NOT_OPEN", "签到通道尚未开启（%s 开始）"
                               % activity.sign_window[0].strftime("%m-%d %H:%M"))
            if state == "closed":
                raise BizError("SIGN_CLOSED", "签到已结束（%s 关闭）"
                               % activity.sign_window[1].strftime("%m-%d %H:%M"))

            registration = self.registrations.get_by_phone(activity.id, phone)
            if not registration:
                raise BizError("NOT_REGISTERED", "未查询到该手机号的报名记录，请先报名")

            exists = self.checkins.get_by_registration(registration.id)
            if exists:
                raise BizError("ALREADY_CHECKED", "您已签到，无需重复操作",
                               extra={"checkin_time": exists["checkin_time"]})

            method = activity.sign_mode
            distance = None
            if method == "dynamic":
                self.verify_token(activity, token)
            if method == "geo":
                if lat is None or lng is None:
                    raise BizError("GEO_REQUIRED", "本次活动需要定位签到，请允许浏览器获取您的位置")
                if not activity.has_geo:
                    raise BizError("GEO_NOT_CONFIGURED", "活动未设置会场坐标，请联系管理员")
                distance = utils.haversine(float(lat), float(lng),
                                           float(activity.geo_lat), float(activity.geo_lng))
                if distance > int(activity.geo_radius or config.DEFAULT_GEO_RADIUS):
                    raise BizError("GEO_FAR", "您距离会场约 %d 米，超出允许范围（%d 米）"
                                   % (distance, activity.geo_radius),
                                   extra={"distance": distance})

            self.checkins.create(registration.id, method, lat, lng, distance)

        return {
            "registration": registration,
            "activity": activity,
            "method": method,
            "distance": distance,
            "checkin_time": utils.now_str(),
        }

    # ---------------------------------------------------------------- 统计
    def stats(self, activity) -> dict:
        valid = self.registrations.count_valid(activity.id)
        checked = self.checkins.count(activity.id)
        recent = self.checkins.recent(activity.id, 6)
        return {
            "registered": valid,
            "checked": checked,
            "unchecked": max(0, valid - checked),
            "rate": int(round(checked * 100.0 / valid)) if valid else 0,
            "recent": [{
                "name": row["name"],
                "masked": row["name"][:1] + "**",
                "college": "",
                "time": row["checkin_time"][11:16] if row["checkin_time"] else "",
                "method": row["method"],
                "distance": row["distance"],
            } for row in recent],
        }

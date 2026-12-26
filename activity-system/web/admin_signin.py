# -*- coding: utf-8 -*-
"""管理端签到大屏：二维码展示、动态令牌下发与实时统计。"""

from domain.checkin_service import CheckinService
from domain.qr import to_svg
from domain.repositories import ActivityRepository
from web.common import json_error, json_ok, render_admin


def board_page(request, activity_id: int):
    activity = ActivityRepository().get(activity_id)
    if not activity:
        from web.admin_activity import redirect
        return redirect("/admin/activities", error="活动不存在或已被删除")

    service = CheckinService()
    token = ""
    expires_in = 0
    if activity.sign_mode == "dynamic":
        issued = service.issue_token(activity)
        token, expires_in = issued["token"], issued["expires_in"]
    sign_url = activity.sign_url(request.base_url, token or None)

    return render_admin(
        request, "admin/signboard.html", active="registrations",
        page_title="签到大屏", standalone=True,
        activity=activity, sign_url=sign_url,
        qr_svg=to_svg(sign_url, module_px=9, dark="#111827"),
        stats=service.stats(activity),
        expires_in=expires_in,
        sign_window_text=activity.sign_window_text)


def api_token(request, activity_id: int):
    activity = ActivityRepository().get(activity_id)
    if not activity:
        return json_error(message="活动不存在", code="ACTIVITY_NOT_FOUND")
    service = CheckinService()
    if activity.sign_mode == "dynamic":
        issued = service.issue_token(activity)
        sign_url = activity.sign_url(request.base_url, issued["token"])
        issued["sign_url"] = sign_url
        issued["svg"] = to_svg(sign_url, module_px=9, dark="#111827")
    else:
        sign_url = activity.sign_url(request.base_url)
        issued = {"token": "", "expires_in": 0, "sign_url": sign_url,
                  "svg": to_svg(sign_url, module_px=9, dark="#111827")}
    issued["stats"] = service.stats(activity)
    return json_ok(issued)


def api_stats(request, activity_id: int):
    activity = ActivityRepository().get(activity_id)
    if not activity:
        return json_error(message="活动不存在", code="ACTIVITY_NOT_FOUND")
    return json_ok(CheckinService().stats(activity))

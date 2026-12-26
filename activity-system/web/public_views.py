# -*- coding: utf-8 -*-
"""参与端视图：首页、宣传页、报名页、签到页与对应接口。

参与人不需要注册与登录，凭分享链接或二维码即可访问；所有写操作都通过
/api/register 与 /api/checkin 两个接口完成，服务端逐项校验后再落库。
"""

from core import utils
from core.db import get_db
from core.http import Response
from domain.checkin_service import CheckinService
from domain.errors import BizError
from domain.qr import to_svg
from domain.registration_service import RegistrationService
from domain.repositories import ActivityRepository, LookupRepository
from web.common import base_context, json_error, json_ok, render


def home(request):
    activities = ActivityRepository().list_published(limit=9)
    upcoming = [item for item in activities if item.status in ("registering", "closed")]
    db = get_db()
    stats = {
        "activities": db.scalar("SELECT COUNT(*) FROM activities WHERE deleted=0 "
                                "AND publish_status='published'", (), 0),
        "registrations": db.scalar("SELECT COUNT(*) FROM registrations WHERE status='valid'", (), 0),
        "checkins": db.scalar("SELECT COUNT(*) FROM checkins", (), 0),
    }
    return render("public/home.html", **base_context(
        request, activities=upcoming or activities, stats=stats,
        page_title="活动报名入口"))


def poster(request, code: str):
    activity = ActivityRepository().get_by_code(code)
    if not activity or activity.publish_status != "published":
        return render("public/message.html", **base_context(
            request, page_title="活动不存在", title="活动不存在或已下线",
            message="该活动可能尚未发布或已经被删除，请联系活动负责人确认链接是否正确。"))
    base = request.base_url
    return render("public/poster.html", **base_context(
        request,
        activity=activity,
        register_url=activity.register_url(base),
        sign_url=activity.sign_url(base),
        qr_svg=to_svg(activity.register_url(base), module_px=6),
        page_title=activity.title,
        standalone=True))


def register_page(request, code: str):
    activity = ActivityRepository().get_by_code(code)
    if not activity:
        return render("public/message.html", **base_context(
            request, page_title="活动不存在", title="活动不存在或已下线",
            message="请确认报名链接是否完整，或联系活动负责人重新获取链接。"))
    colleges = LookupRepository().colleges()
    return render("public/register.html", **base_context(
        request,
        activity=activity,
        colleges=colleges,
        can_register=activity.can_register,
        hint=activity.register_hint,
        left_text=utils.human_left(activity.register_deadline),
        page_title="报名 · " + activity.title,
        standalone=True))


def sign_page(request, code: str):
    activity = ActivityRepository().get_by_code(code)
    if not activity:
        return render("public/message.html", **base_context(
            request, page_title="活动不存在", title="活动不存在或已下线",
            message="请重新扫描会场的签到二维码。"))
    token = request.query.get("t", "")
    return render("public/sign.html", **base_context(
        request,
        activity=activity,
        token=token,
        sign_state=activity.sign_state,
        page_title="签到 · " + activity.title,
        standalone=True))


# ---------------------------------------------------------------------------
# 接口
# ---------------------------------------------------------------------------
def api_register(request):
    form = request.form
    service = RegistrationService()
    try:
        result = service.register(form.get("code"), form.get("name"),
                                  form.get("phone"), form.get("college_id"))
    except BizError as error:
        return json_error(error)

    activity = result["activity"]
    return json_ok({
        "reg_no": result["reg_no"],
        "name": form.get("name", "").strip(),
        "registered": result["registered_count"],
        "capacity": activity.capacity,
        "title": activity.title,
        "time_text": activity.time_text,
        "location": activity.location,
        "sign_mode_text": activity.sign_mode_text,
        "sign_window_text": activity.sign_window_text,
        "phone_hint": utils.mask_phone(form.get("phone", "")),
    }, message="报名成功")


def api_checkin(request):
    form = request.form
    service = CheckinService()
    distance = form.get("distance")
    try:
        result = service.checkin(
            form.get("code"), form.get("phone"), form.get("token"),
            form.get("lat") or None, form.get("lng") or None)
    except BizError as error:
        return json_error(error)

    registration = result["registration"]
    return json_ok({
        "name": registration.name,
        "masked_phone": registration.masked_phone,
        "reg_no": registration.reg_no,
        "checkin_time": result["checkin_time"],
        "method_text": {"basic": "扫码签到", "geo": "定位签到",
                        "dynamic": "动态码签到"}.get(result["method"], result["method"]),
        "distance": result["distance"],
        "activity_title": result["activity"].title,
    }, message="签到成功")


def api_health(request):
    return json_ok({"status": "ok"}, message="服务运行中")


# ---------------------------------------------------------------------------
# 结果页（报名 / 签到凭证，可通过链接回看，也便于无脚本环境降级）
# ---------------------------------------------------------------------------
def register_result(request, code: str):
    """报名成功凭证页：凭报名编号 + 手机号查看。"""
    activity = ActivityRepository().get_by_code(code)
    if not activity:
        return render("public/message.html", **base_context(
            request, page_title="活动不存在", title="活动不存在或已下线",
            message="请确认报名链接是否完整。"))
    reg_no = (request.query.get("no") or "").strip()
    phone = (request.query.get("phone") or "").strip()
    registration = None
    if reg_no and utils.is_valid_phone(phone):
        db = get_db()
        row = db.query_one(
            "SELECT r.*, c.name AS college_name FROM registrations r "
            "JOIN colleges c ON c.id=r.college_id "
            "WHERE r.reg_no=? AND r.phone=? AND r.activity_id=?",
            (reg_no, phone, activity.id))
        registration = row
    if not registration:
        return render("public/message.html", **base_context(
            request, page_title="报名记录不存在", title="未找到对应的报名记录",
            message="请确认报名编号与报名手机号是否正确，或重新扫码报名。"))
    return render("public/result.html", **base_context(
        request,
        kind="register",
        activity=activity,
        registration=registration,
        page_title="报名成功 · " + activity.title,
        standalone=True))


def checkin_result(request, code: str):
    """签到成功凭证页：签到完成后可回看签到时间与签到方式。"""
    activity = ActivityRepository().get_by_code(code)
    if not activity:
        return render("public/message.html", **base_context(
            request, page_title="活动不存在", title="活动不存在或已下线",
            message="请重新扫描会场的签到二维码。"))
    reg_no = (request.query.get("no") or "").strip()
    phone = (request.query.get("phone") or "").strip()
    record = None
    if reg_no and utils.is_valid_phone(phone):
        db = get_db()
        record = db.query_one(
            "SELECT r.name, r.phone, r.reg_no, c.checkin_time, c.method, c.distance "
            "FROM registrations r JOIN checkins c ON c.registration_id = r.id "
            "WHERE r.reg_no=? AND r.phone=? AND r.activity_id=?",
            (reg_no, phone, activity.id))
    if not record:
        return render("public/message.html", **base_context(
            request, page_title="签到记录不存在", title="未找到签到记录",
            message="请确认报名编号与手机号，或现场重新扫码签到。"))
    return render("public/result.html", **base_context(
        request,
        kind="checkin",
        activity=activity,
        record=record,
        page_title="签到凭证 · " + activity.title,
        standalone=True))


def api_activity(request, code: str):
    activity = ActivityRepository().get_by_code(code)
    if not activity:
        return json_error(message="活动不存在", code="ACTIVITY_NOT_FOUND")
    return json_ok({
        "id": activity.id,
        "code": activity.code,
        "title": activity.title,
        "status": activity.status,
        "status_text": activity.status_text,
        "can_register": activity.can_register,
        "registered": activity.registered_count,
        "capacity": activity.capacity,
        "remaining": activity.remaining,
    })


def robots(request):
    return Response("User-agent: *\nDisallow: /admin\n",
                    content_type="text/plain; charset=utf-8")

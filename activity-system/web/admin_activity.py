# -*- coding: utf-8 -*-
"""管理端活动管理：列表、创建、编辑、详情、发布、删除与附件下载。"""

import os
from urllib.parse import quote

import config
from core import utils
from core.http import Response
from domain.activity_service import ActivityService
from domain.errors import BizError
from domain.qr import to_svg
from domain.repositories import (ActivityRepository, AttachmentRepository,
                                 LookupRepository, RegistrationRepository)
from web.common import (base_context, page_params, pagination, render,
                        render_admin, url_with)

FORM_FIELDS = ("title", "type_id", "intro", "start_time", "end_time", "location",
               "register_deadline", "capacity", "live_url", "sign_mode",
               "geo_lat", "geo_lng", "geo_radius")


def redirect(path: str, message: str = None, error: str = None) -> Response:
    if message:
        path += ("&" if "?" in path else "?") + "msg=" + quote(message)
    if error:
        path += ("&" if "?" in path else "?") + "err=" + quote(error)
    return Response.redirect(path)


def _for_input(value) -> str:
    """把数据库中的 'YYYY-MM-DD HH:MM' 转成 datetime-local 需要的 'T' 分隔格式。"""
    return (value or "").replace(" ", "T")


def _values_from_activity(activity) -> dict:
    values = {field: getattr(activity, field, "") for field in FORM_FIELDS}
    values["live_url"] = activity.live_url or ""
    values["geo_lat"] = "" if activity.geo_lat is None else activity.geo_lat
    values["geo_lng"] = "" if activity.geo_lng is None else activity.geo_lng
    values["geo_radius"] = activity.geo_radius or config.DEFAULT_GEO_RADIUS
    for field in ("start_time", "end_time", "register_deadline"):
        values[field] = _for_input(values[field])
    return values


def _values_from_form(form: dict) -> dict:
    values = {field: (form.get(field) or "") for field in FORM_FIELDS}
    values["sign_mode"] = form.get("sign_mode") or "basic"
    values["geo_radius"] = form.get("geo_radius") or config.DEFAULT_GEO_RADIUS
    for field in ("start_time", "end_time", "register_deadline"):
        values[field] = _for_input(values[field])
    return values


def _form_context(request, **kwargs) -> dict:
    kwargs.setdefault("active", "activities")
    return base_context(request, types=LookupRepository().activity_types(), **kwargs)


# ---------------------------------------------------------------------------
# 列表
# ---------------------------------------------------------------------------
def list_page(request):
    repo = ActivityRepository()
    keyword = (request.query.get("keyword") or "").strip()
    type_id = request.get_int("type_id")
    status = request.query.get("status", "")
    start_from = request.query.get("start_from", "")
    start_to = request.query.get("start_to", "")
    params = page_params(request, size=8)
    activities, total = repo.list(keyword, type_id, status, start_from, start_to,
                                  params["page"], params["size"])
    return render_admin(
        request, "admin/activities.html", active="activities",
        page_title="活动管理",
        activities=activities, total=total,
        pagination=pagination(request, total, params["page"], params["size"]),
        keyword=keyword, type_id=type_id, status=status,
        start_from=start_from, start_to=start_to,
        types=LookupRepository().activity_types(),
        counts=repo.count_by_status())


# ---------------------------------------------------------------------------
# 创建 / 编辑
# ---------------------------------------------------------------------------
def create_page(request):
    return render("admin/activity_form.html", **_form_context(
        request, page_title="新建活动", mode="new", activity=None,
        v={"sign_mode": "basic", "geo_radius": config.DEFAULT_GEO_RADIUS,
           "start_time": "", "end_time": "", "register_deadline": ""},
        attachments=[], error=""))


def create_post(request):
    service = ActivityService()
    form = request.form
    try:
        activity = service.create(form, request.session["uid"])
    except BizError as error:
        return render("admin/activity_form.html", **_form_context(
            request, page_title="新建活动", mode="new", activity=None,
            v=_values_from_form(form), attachments=[], error=error.message))

    for upload in request.files:
        try:
            service.save_attachment(activity.id, upload)
        except BizError:
            continue

    if (form.get("action") or "") == "publish":
        service.publish(activity.id, request.session["uid"])
        return redirect("/admin/activities/%d/poster" % activity.id, "活动已创建并发布")
    return redirect("/admin/activities", "活动已创建，当前为未发布状态")


def edit_page(request, activity_id: int):
    activity = ActivityRepository().get(activity_id)
    if not activity:
        return redirect("/admin/activities", error="活动不存在或已被删除")
    return render("admin/activity_form.html", **_form_context(
        request, page_title="编辑活动", mode="edit", activity=activity,
        v=_values_from_activity(activity),
        attachments=AttachmentRepository().list_by_activity(activity_id),
        error=""))


def update_post(request, activity_id: int):
    service = ActivityService()
    form = request.form
    activity = ActivityRepository().get(activity_id)
    if not activity:
        return redirect("/admin/activities", error="活动不存在或已被删除")
    try:
        service.update(activity_id, form, request.session["uid"])
    except BizError as error:
        return render("admin/activity_form.html", **_form_context(
            request, page_title="编辑活动", mode="edit", activity=activity,
            v=_values_from_form(form),
            attachments=AttachmentRepository().list_by_activity(activity_id),
            error=error.message))

    for upload in request.files:
        try:
            service.save_attachment(activity_id, upload)
        except BizError:
            continue

    if (form.get("action") or "") == "publish":
        service.publish(activity_id, request.session["uid"])
        return redirect("/admin/activities/%d/poster" % activity_id,
                        "活动已更新并发布，宣传页已重新生成")
    return redirect("/admin/activities/%d" % activity_id, "活动信息已保存")


# ---------------------------------------------------------------------------
# 详情
# ---------------------------------------------------------------------------
def detail_page(request, activity_id: int):
    activity = ActivityRepository().get(activity_id)
    if not activity:
        return redirect("/admin/activities", error="活动不存在或已被删除")
    registrations, _ = RegistrationRepository().list_by_activity(activity_id, size=6)
    base = request.base_url
    return render_admin(
        request, "admin/activity_detail.html", active="activities",
        page_title=activity.title,
        activity=activity,
        registrations=registrations,
        attachments=AttachmentRepository().list_by_activity(activity_id),
        register_url=activity.register_url(base),
        sign_url=activity.sign_url(base),
        qr_svg=to_svg(activity.register_url(base), module_px=5))


# ---------------------------------------------------------------------------
# 操作
# ---------------------------------------------------------------------------
def delete_post(request, activity_id: int):
    service = ActivityService()
    try:
        activity = service.delete(activity_id, request.session["uid"])
    except BizError as error:
        return redirect("/admin/activities", error=error.message)
    return redirect("/admin/activities",
                    "活动“%s”已删除，%d 条报名记录保留" % (activity.title,
                                                          activity.registered_count))


def publish_post(request, activity_id: int):
    service = ActivityService()
    try:
        service.publish(activity_id, request.session["uid"])
    except BizError as error:
        return redirect("/admin/activities/%d" % activity_id, error=error.message)
    return redirect("/admin/activities/%d/poster" % activity_id, "活动已发布")


def poster_page(request, activity_id: int):
    activity = ActivityRepository().get(activity_id)
    if not activity:
        return redirect("/admin/activities", error="活动不存在或已被删除")
    base = request.base_url
    return render_admin(
        request, "admin/poster_manage.html", active="activities",
        page_title="活动发布与宣传页",
        activity=activity,
        poster_url=activity.poster_url(base),
        register_url=activity.register_url(base),
        sign_url=activity.sign_url(base),
        qr_svg=to_svg(activity.register_url(base), module_px=6),
        qr_png_url="/admin/activities/%d/qr.png?size=8" % activity_id,
        attachments=AttachmentRepository().list_by_activity(activity_id))


def poster_regenerate(request, activity_id: int):
    service = ActivityService()
    try:
        service.regenerate_poster(activity_id, request.session["uid"])
    except BizError as error:
        return redirect("/admin/activities/%d/poster" % activity_id, error=error.message)
    return redirect("/admin/activities/%d/poster" % activity_id,
                    "宣传页已按最新信息重新生成，已报名人员保持不变")


def api_qr_png(request, activity_id: int):
    from domain.qr import to_png_bytes
    activity = ActivityRepository().get(activity_id)
    if not activity:
        return Response.not_found("活动不存在")
    size = max(2, min(20, request.get_int("size", 8)))
    token = request.query.get("t")
    url = activity.sign_url(request.base_url, token) if token else activity.register_url(
        request.base_url)
    data = to_png_bytes(url, module_px=size)
    return Response.binary(data, filename="%s-二维码.png" % activity.code,
                           content_type="image/png")


def attachment_download(request, attachment_id: int):
    attachment = AttachmentRepository().get(attachment_id)
    if not attachment:
        return Response.not_found("附件不存在")
    path = os.path.join(config.UPLOAD_DIR, attachment.stored_name)
    if not os.path.isfile(path):
        return Response.not_found("附件文件已丢失")
    with open(path, "rb") as fp:
        data = fp.read()
    return Response.binary(data, filename=attachment.filename, download=True)

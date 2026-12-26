# -*- coding: utf-8 -*-
"""管理端报名管理：名单查询、备注、取消报名与名单导出。"""

from urllib.parse import quote

from core.http import Response
from domain.activity_service import ActivityService
from domain.errors import BizError
from domain.registration_service import RegistrationService
from domain.repositories import ActivityRepository, LookupRepository
from domain.xlsx import build_xlsx
from web.common import (json_error, json_ok, page_params, pagination, render_admin)


def _pick_activity(request):
    repo = ActivityRepository()
    activity_id = request.get_int("activity_id")
    if activity_id:
        return repo.get(activity_id)
    activities, _ = repo.list(size=1)
    return activities[0] if activities else None


def list_page(request):
    activities, _ = ActivityRepository().list(size=100)
    activity = _pick_activity(request)
    if not activity:
        return render_admin(request, "admin/registrations.html", active="registrations",
                            page_title="报名名单", activities=[], activity=None,
                            registrations=[], stats={}, error="暂无可管理的活动，请先创建活动")

    service = RegistrationService()
    keyword = (request.query.get("keyword") or "").strip()
    college_id = request.get_int("college_id")
    status = request.query.get("status", "")
    checkin = request.query.get("checkin", "")
    params = page_params(request, size=8)
    registrations, total = service.page(activity.id, keyword, college_id, status,
                                        checkin, params["page"], params["size"])
    stats = service.statistics(activity)

    export_url = "/admin/registrations/export?activity_id=%d" % activity.id
    for key in ("keyword", "college_id", "status"):
        value = request.query.get(key, "")
        if value:
            export_url += "&%s=%s" % (key, quote(str(value)))

    return render_admin(
        request, "admin/registrations.html", active="registrations",
        page_title="报名名单",
        activities=activities, activity=activity,
        registrations=registrations, stats=stats,
        pagination=pagination(request, total, params["page"], params["size"]),
        keyword=keyword, college_id=college_id, status=status, checkin=checkin,
        colleges=LookupRepository().colleges(),
        export_url=export_url, total=total, error="")


def api_cancel(request, registration_id: int):
    form = request.form
    reason = (form.get("reason") or "").strip()
    service = RegistrationService()
    try:
        result = service.cancel(registration_id, request.session["uid"], reason)
    except BizError as error:
        return json_error(error)
    activity = ActivityRepository().get(result["activity_id"])
    return json_ok({"statistics": service.statistics(activity) if activity else {}},
                   message="已取消该报名，名额已释放")


def api_remark(request, registration_id: int):
    form = request.form
    service = RegistrationService()
    try:
        service.set_remark(registration_id, (form.get("remark") or "").strip(),
                           request.session["uid"])
    except BizError as error:
        return json_error(error)
    return json_ok(message="备注已保存")


def export(request):
    activity = _pick_activity(request)
    if not activity:
        return Response.not_found("没有可导出的活动")
    keyword = (request.query.get("keyword") or "").strip()
    college_id = request.get_int("college_id")
    status = request.query.get("status", "")
    rows = RegistrationService().export(activity.id, keyword, college_id, status)

    headers = ["序号", "报名编号", "姓名", "手机号", "学院", "报名时间",
               "报名状态", "签到时间", "签到方式", "签到距离(米)", "备注"]
    method_text = {"basic": "扫码签到", "geo": "定位签到", "dynamic": "动态码签到"}
    data = []
    for index, item in enumerate(rows, start=1):
        data.append([
            index, item.reg_no, item.name, item.phone, item.college_name,
            item.created_at, "有效" if item.status == "valid" else "已取消",
            item.checkin_time or "", method_text.get(item.checkin_method, ""),
            item.distance if item.distance is not None else "",
            item.remark or "",
        ])
    content = build_xlsx(headers, data, sheet_name="报名名单")
    filename = "%s-%s-报名名单.xlsx" % (activity.code, activity.title[:20])
    return Response.binary(
        content, filename=filename, download=True,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

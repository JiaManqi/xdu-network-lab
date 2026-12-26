# -*- coding: utf-8 -*-
"""管理员登录与退出。"""

import config
import core.auth as auth
from core.http import Response
from domain.repositories import AdminRepository, LogRepository
from web.common import base_context, render


def login_page(request):
    if request.session:
        return Response.redirect("/admin")
    return render("admin/login.html", **base_context(
        request, page_title="管理员登录", standalone=True,
        next_url=request.query.get("next", "/admin"), error="", username=""))


def login_post(request):
    form = request.form
    username = (form.get("username") or "").strip()
    password = form.get("password") or ""
    next_url = form.get("next") or "/admin"
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = "/admin"

    context = base_context(request, page_title="管理员登录", standalone=True,
                           next_url=next_url, username=username)

    if auth.is_locked(username):
        context["error"] = "连续登录失败次数过多，请 %d 秒后再试" % auth.lock_remaining(username)
        return render("admin/login.html", **context)

    admin = AdminRepository().get_by_username(username)
    if not admin or admin.status != 1 or not auth.verify_password(password, admin.password_hash):
        auth.record_failure(username)
        context["error"] = "账号或密码不正确" if admin else "账号不存在或密码不正确"
        return render("admin/login.html", **context)

    auth.clear_failures(username)
    token = auth.create_token({
        "uid": admin.id,
        "username": admin.username,
        "real_name": admin.real_name,
        "role": admin.role,
    })
    LogRepository().write(admin.id, "登录系统", "admin", admin.id, admin.real_name)
    response = Response.redirect(next_url)
    response.set_cookie(config.SESSION_COOKIE, token, max_age=config.SESSION_TTL)
    return response


def logout(request):
    response = Response.redirect("/admin/login?msg=已安全退出")
    response.set_cookie(config.SESSION_COOKIE, "", max_age=0)
    return response


def demo_login(request):
    """本地演示与自动化截图用的免密登录（需 ACTIVITY_DEMO_LOGIN=1）。"""
    if not config.DEMO_LOGIN:
        return Response.not_found("该功能未开启")
    username = request.query.get("username", "admin")
    admin = AdminRepository().get_by_username(username)
    if not admin or admin.status != 1:
        return Response.not_found("演示账号不存在")
    token = auth.create_token({
        "uid": admin.id,
        "username": admin.username,
        "real_name": admin.real_name,
        "role": admin.role,
    })
    response = Response.redirect(request.query.get("next") or "/admin")
    response.set_cookie(config.SESSION_COOKIE, token, max_age=config.SESSION_TTL)
    return response

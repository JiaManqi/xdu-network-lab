# -*- coding: utf-8 -*-
"""路由注册表：把 URL 映射到视图函数。

约定：以 /admin 与 /api/admin 开头的路由默认需要登录，
参与端（/、/p/、/r/、/s/ 与 /api/register、/api/checkin）为白名单。
"""

from web import admin_activity, admin_auth, admin_dashboard, admin_registration
from web import admin_signin, public_views


def register(router) -> None:
    # ------------------------------------------------------------- 参与端
    router.get("/", public_views.home, login_required=False)
    router.get("/p/<code>", public_views.poster, login_required=False)
    router.get("/r/<code>", public_views.register_page, login_required=False)
    router.get("/r/<code>/ok", public_views.register_result, login_required=False)
    router.get("/s/<code>", public_views.sign_page, login_required=False)
    router.get("/s/<code>/ok", public_views.checkin_result, login_required=False)
    router.get("/robots.txt", public_views.robots, login_required=False)
    router.get("/api/health", public_views.api_health, login_required=False)
    router.get("/api/activities/<code>", public_views.api_activity, login_required=False)
    router.post("/api/register", public_views.api_register, login_required=False)
    router.post("/api/checkin", public_views.api_checkin, login_required=False)

    # ------------------------------------------------------------- 登录
    router.get("/admin/login", admin_auth.login_page, login_required=False)
    router.post("/admin/login", admin_auth.login_post, login_required=False)
    router.post("/admin/logout", admin_auth.logout)
    router.get("/demo/login", admin_auth.demo_login, login_required=False)

    # ------------------------------------------------------------- 看板
    router.get("/admin", admin_dashboard.dashboard)
    router.get("/admin/logs", admin_dashboard.logs_page)

    # ------------------------------------------------------------- 活动
    router.get("/admin/activities", admin_activity.list_page)
    router.get("/admin/activities/new", admin_activity.create_page)
    router.post("/admin/activities", admin_activity.create_post)
    router.get("/admin/activities/<int:activity_id>", admin_activity.detail_page)
    router.get("/admin/activities/<int:activity_id>/edit", admin_activity.edit_page)
    router.post("/admin/activities/<int:activity_id>", admin_activity.update_post)
    router.post("/admin/activities/<int:activity_id>/delete", admin_activity.delete_post)
    router.post("/admin/activities/<int:activity_id>/publish", admin_activity.publish_post)
    router.get("/admin/activities/<int:activity_id>/poster", admin_activity.poster_page)
    router.post("/admin/activities/<int:activity_id>/poster", admin_activity.poster_regenerate)
    router.get("/admin/activities/<int:activity_id>/qr.png", admin_activity.api_qr_png)
    router.get("/admin/attachments/<int:attachment_id>", admin_activity.attachment_download)

    # ------------------------------------------------------------- 报名
    router.get("/admin/registrations", admin_registration.list_page)
    router.get("/admin/registrations/export", admin_registration.export)
    router.post("/api/admin/registrations/<int:registration_id>/cancel",
                admin_registration.api_cancel)
    router.post("/api/admin/registrations/<int:registration_id>/remark",
                admin_registration.api_remark)

    # ------------------------------------------------------------- 签到
    router.get("/admin/activities/<int:activity_id>/signboard", admin_signin.board_page)
    router.get("/api/admin/activities/<int:activity_id>/sign-token", admin_signin.api_token)
    router.get("/api/admin/activities/<int:activity_id>/sign-stats", admin_signin.api_stats)

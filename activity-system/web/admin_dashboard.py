# -*- coding: utf-8 -*-
"""管理端首页（数据看板）与操作日志。"""

from datetime import timedelta

from core import utils
from core.db import get_db
from domain.repositories import (ActivityRepository, LogRepository,
                                 RegistrationRepository)
from web.common import render_admin


def _trend(days: int = 7) -> list:
    db = get_db()
    today = utils.now().date()
    labels, counts = [], []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        key = day.strftime("%Y-%m-%d")
        count = int(db.scalar(
            "SELECT COUNT(*) FROM registrations WHERE substr(created_at,1,10)=? "
            "AND status='valid'", (key,), 0))
        labels.append(day.strftime("%m-%d"))
        counts.append(count)
    peak = max(counts) or 1
    return [{"label": labels[i], "count": counts[i],
             "height": int(round(counts[i] * 100.0 / peak))} for i in range(days)]


def dashboard(request):
    activity_repo = ActivityRepository()
    counts = activity_repo.count_by_status()
    db = get_db()
    total_registrations = int(db.scalar(
        "SELECT COUNT(*) FROM registrations WHERE status='valid'", (), 0))
    total_checkins = int(db.scalar("SELECT COUNT(*) FROM checkins", (), 0))
    today = utils.now().strftime("%Y-%m-%d")
    today_registrations = int(db.scalar(
        "SELECT COUNT(*) FROM registrations WHERE substr(created_at,1,10)=?", (today,), 0))

    activities, _ = activity_repo.list(size=6)
    recent_registrations = RegistrationRepository().recent(6)
    rate = int(round(total_checkins * 100.0 / total_registrations)) if total_registrations else 0

    return render_admin(
        request, "admin/dashboard.html", active="dashboard",
        page_title="数据看板",
        counts=counts,
        total_registrations=total_registrations,
        total_checkins=total_checkins,
        today_registrations=today_registrations,
        checkin_rate=rate,
        activities=activities,
        recent_registrations=recent_registrations,
        trend=_trend())


def logs_page(request):
    records = LogRepository().list(120)
    return render_admin(request, "admin/logs.html", active="logs",
                        page_title="操作日志", records=records)

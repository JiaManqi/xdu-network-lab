# -*- coding: utf-8 -*-
"""通用工具：时间、校验、距离计算与文本格式化。"""

import hashlib
import html
import math
import re
from datetime import datetime, timedelta

DT_FORMAT = "%Y-%m-%d %H:%M"
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


# --------------------------------------------------------------------- 时间
def now() -> datetime:
    return datetime.now()


def now_str() -> str:
    return now().strftime(DT_FORMAT)


def to_str(value: datetime) -> str:
    return value.strftime(DT_FORMAT)


def parse_dt(value):
    """把 'YYYY-MM-DD HH:MM'（或带秒）字符串解析为 datetime，失败返回 None。"""
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    value = str(value).strip().replace("T", " ")
    for fmt in (DT_FORMAT, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def fmt_dt(value, fmt: str = DT_FORMAT) -> str:
    dt = parse_dt(value)
    return dt.strftime(fmt) if dt else ""


def fmt_date(value) -> str:
    return fmt_dt(value, "%Y-%m-%d")


def fmt_weekday(value) -> str:
    dt = parse_dt(value)
    return WEEKDAYS[dt.weekday()] if dt else ""


def fmt_dt_minute(value) -> str:
    """列表里更紧凑的时间展示：12-09 18:30。"""
    return fmt_dt(value, "%m-%d %H:%M")


def split_period(start, end) -> str:
    """把活动时间格式化为 '2026-12-09 18:30 ~ 20:30' 或跨天完整展示。"""
    s, e = parse_dt(start), parse_dt(end)
    if not s or not e:
        return ""
    if s.date() == e.date():
        return "%s ~ %s" % (s.strftime(DT_FORMAT), e.strftime("%H:%M"))
    return "%s ~ %s" % (s.strftime(DT_FORMAT), e.strftime(DT_FORMAT))


def human_left(deadline) -> str:
    """距离报名截止还剩多久，用于参与端提示。"""
    dt = parse_dt(deadline)
    if not dt:
        return ""
    delta = dt - now()
    if delta.total_seconds() <= 0:
        return "已截止"
    if delta.days >= 1:
        return "剩余 %d 天" % delta.days
    hours = delta.seconds // 3600
    if hours >= 1:
        return "剩余 %d 小时" % hours
    return "剩余 %d 分钟" % max(1, delta.seconds // 60)


# --------------------------------------------------------------------- 校验
_PHONE_RE = re.compile(r"^1[3-9]\d{9}$")


def is_valid_phone(phone: str) -> bool:
    return bool(_PHONE_RE.match((phone or "").strip()))


def mask_phone(phone: str) -> str:
    phone = (phone or "").strip()
    if len(phone) != 11:
        return phone
    return phone[:3] + "****" + phone[-4:]


def is_valid_name(name: str) -> bool:
    name = (name or "").strip()
    return 2 <= len(name) <= 20


def is_valid_url(url: str) -> bool:
    url = (url or "").strip()
    return url == "" or url.startswith("http://") or url.startswith("https://")


def safe_int(value, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def short_text(text: str, limit: int = 40) -> str:
    text = (text or "").strip().replace("\n", " ")
    return text if len(text) <= limit else text[:limit] + "…"


# --------------------------------------------------------------------- 距离
def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    """返回两点间的大圆距离（米）。"""
    radius = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (math.sin(d_phi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2)
    return int(2 * radius * math.asin(math.sqrt(a)))


# --------------------------------------------------------------------- 其他
def escape(text) -> str:
    return html.escape("" if text is None else str(text), quote=True)


def build_signature(*parts) -> str:
    raw = "|".join(str(p) for p in parts)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


def humanize_size(size: int) -> str:
    size = safe_int(size)
    if size < 1024:
        return "%d B" % size
    if size < 1024 * 1024:
        return "%.0f KB" % (size / 1024)
    return "%.1f MB" % (size / 1024 / 1024)


def deadline_passed(deadline) -> bool:
    dt = parse_dt(deadline)
    return bool(dt and now() > dt)


def days_between(start, end) -> int:
    s, e = parse_dt(start), parse_dt(end)
    return (e - s).days if s and e else 0


def offset_minutes(value: datetime, minutes: int) -> datetime:
    return value + timedelta(minutes=minutes)

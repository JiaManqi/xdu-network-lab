# -*- coding: utf-8 -*-
"""视图公共工具：统一的渲染上下文、分页与错误响应。"""

import math
from urllib.parse import urlencode

import config
from core import utils
from core.http import Response
from core.template import get_env
from domain.errors import BizError

APP_NAME = "高校学生活动全流程管理系统"
APP_SHORT = "活动全流程管理"
SIGN_MODE_TEXT = {"basic": "基础签到", "geo": "定位签到", "dynamic": "动态码签到"}


class Box(dict):
    """字典的属性访问包装，便于在模板中写 stats.valid 这样的表达式。"""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)


def boxify(value):
    if isinstance(value, dict) and not isinstance(value, Box):
        return Box({key: boxify(item) for key, item in value.items()})
    if isinstance(value, list):
        return [boxify(item) for item in value]
    return value


def render(name: str, **context) -> Response:
    return Response.html(get_env().render(name, context))


def base_context(request, **kwargs) -> dict:
    data = {
        "request": request,
        "admin": request.session,
        "app_name": APP_NAME,
        "app_short": APP_SHORT,
        "now_text": utils.now_str(),
        "sign_mode_text": SIGN_MODE_TEXT,
        "msg": request.query.get("msg", ""),
        "err": request.query.get("err", ""),
    }
    data.update(kwargs)
    return {key: boxify(value) for key, value in data.items()}


def render_admin(request, name: str, active: str = "", **context) -> Response:
    context.setdefault("active", active)
    return render(name, **base_context(request, **context))


def json_ok(data=None, message: str = "操作成功") -> Response:
    return Response.json({"code": 0, "message": message, "data": data})


def json_error(error: BizError = None, message: str = None, code: str = "ERROR") -> Response:
    if error is not None:
        return Response.json(error.to_dict(), status=error.status if error.status != 400 else 200)
    return Response.json({"code": code, "message": message or "操作失败"})


def page_params(request, size: int = 10) -> dict:
    page = max(1, request.get_int("page", 1))
    return {"page": page, "size": size}


def url_with(request, **overrides) -> str:
    params = {k: v for k, v in request.query.items() if v not in ("", None)}
    params.update({k: v for k, v in overrides.items() if v not in ("", None)})
    for key, value in overrides.items():
        if value in ("", None):
            params.pop(key, None)
    query = urlencode(params)
    return request.path + (("?" + query) if query else "")


def pagination(request, total: int, page: int, size: int) -> dict:
    pages = max(1, int(math.ceil(total / float(size)))) if size else 1
    page = min(max(1, page), pages)
    window = []
    start = max(1, page - 2)
    end = min(pages, start + 4)
    start = max(1, end - 4)
    for index in range(start, end + 1):
        window.append({"page": index, "url": url_with(request, page=index),
                       "active": index == page})
    return {
        "total": total,
        "page": page,
        "size": size,
        "pages": pages,
        "page_links": window,
        "has_prev": page > 1,
        "has_next": page < pages,
        "prev_url": url_with(request, page=page - 1),
        "next_url": url_with(request, page=page + 1),
        "first_index": (page - 1) * size + 1 if total else 0,
        "last_index": min(total, page * size),
    }


def admin_required(request):
    """返回当前登录管理员，未登录返回 None（路由已提前拦截）。"""
    return request.session if request.session else None


def today_prefix() -> str:
    return utils.now().strftime("%Y-%m-%d")

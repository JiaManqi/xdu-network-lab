# -*- coding: utf-8 -*-
"""HTTP 基础设施：请求/响应对象、路由、静态文件服务与服务器。

仅依赖标准库 http.server，因此整个系统无需安装任何第三方包即可运行。
"""

import json
import mimetypes
import os
import re
import socket
import sys
import threading
import traceback
from datetime import datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

import config
import core.auth as auth
from core.template import get_env


# ---------------------------------------------------------------------------
# 响应
# ---------------------------------------------------------------------------
class Response:
    def __init__(self, body=b"", status: int = 200, headers: dict = None,
                 content_type: str = "text/html; charset=utf-8"):
        self.status = status
        self.headers = {"Content-Type": content_type}
        if headers:
            self.headers.update(headers)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.body = body or b""
        self.cookies = []

    # ---------------------------------------------------------------- 工厂
    @classmethod
    def html(cls, text: str, status: int = 200) -> "Response":
        return cls(text, status=status)

    @classmethod
    def json(cls, data, status: int = 200) -> "Response":
        payload = json.dumps(data, ensure_ascii=False, default=str)
        return cls(payload, status=status, content_type="application/json; charset=utf-8")

    @classmethod
    def redirect(cls, location: str, status: int = 302) -> "Response":
        return cls(b"", status=status, headers={"Location": location})

    @classmethod
    def not_found(cls, message: str = "页面不存在") -> "Response":
        return cls(_error_page(404, message), status=404)

    @classmethod
    def forbidden(cls, message: str = "没有访问权限") -> "Response":
        return cls(_error_page(403, message), status=403)

    @classmethod
    def binary(cls, data: bytes, filename: str = None, download: bool = False,
               content_type: str = "application/octet-stream") -> "Response":
        headers = {}
        if filename:
            disposition = "attachment" if download else "inline"
            headers["Content-Disposition"] = "%s; filename*=UTF-8''%s" % (
                disposition, quote(filename))
        return cls(data, headers=headers, content_type=content_type)

    # ---------------------------------------------------------------- Cookie
    def set_cookie(self, name: str, value: str, max_age: int = None,
                   path: str = "/", http_only: bool = True) -> "Response":
        parts = ["%s=%s" % (name, value), "Path=%s" % path, "SameSite=Lax"]
        if max_age is not None:
            parts.append("Max-Age=%d" % max_age)
        if http_only:
            parts.append("HttpOnly")
        self.cookies.append("; ".join(parts))
        return self


def _error_page(status: int, message: str) -> bytes:
    return ("""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>%d</title><style>body{font-family:"Microsoft YaHei",sans-serif;background:#f4f6fa;
display:flex;align-items:center;justify-content:center;height:100vh;margin:0;color:#2d3748}
.box{text-align:center}h1{font-size:64px;margin:0;color:#2d5580}p{color:#718096}
a{color:#2d5580}</style></head><body><div class="box"><h1>%d</h1>
<p>%s</p><p><a href="/">返回首页</a></p></div></body></html>"""
            % (status, status, message)).encode("utf-8")


# ---------------------------------------------------------------------------
# 请求
# ---------------------------------------------------------------------------
class UploadedFile:
    def __init__(self, field: str, filename: str, content: bytes):
        self.field = field
        self.filename = filename
        self.content = content

    @property
    def size(self) -> int:
        return len(self.content)


class Request:
    def __init__(self, method: str, raw_path: str, headers: dict, body: bytes,
                 client: str = "127.0.0.1"):
        self.method = method.upper()
        self.headers = {k.lower(): v for k, v in headers.items()}
        self.body = body or b""
        self.client = client
        parts = urlsplit(raw_path)
        self.path = unquote(parts.path) or "/"
        self.query = {k: v[0] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        self.params = {}
        self.session = None
        self.files = []
        self._form = None

    # ---------------------------------------------------------------- 参数
    @property
    def form(self) -> dict:
        if self._form is None:
            self._form = self._parse_form()
        return self._form

    def _parse_form(self) -> dict:
        content_type = self.headers.get("content-type", "")
        if content_type.startswith("application/json"):
            try:
                data = json.loads(self.body.decode("utf-8") or "{}")
                return data if isinstance(data, dict) else {}
            except (ValueError, UnicodeDecodeError):
                return {}
        if content_type.startswith("multipart/form-data"):
            return self._parse_multipart(content_type)
        if content_type.startswith("application/x-www-form-urlencoded"):
            text = self.body.decode("utf-8", "replace")
            return {k: v[0] for k, v in parse_qs(text, keep_blank_values=True).items()}
        return {}

    def _parse_multipart(self, content_type: str) -> dict:
        match = re.search(r'boundary="?([^";]+)"?', content_type)
        if not match:
            return {}
        boundary = match.group(1).encode("latin-1")
        segments = self.body.split(b"--" + boundary)
        data = {}
        for segment in segments:
            if not segment or segment in (b"--\r\n", b"--"):
                continue
            segment = segment.lstrip(b"\r\n")
            if b"\r\n\r\n" not in segment:
                continue
            raw_headers, content = segment.split(b"\r\n\r\n", 1)
            if content.endswith(b"\r\n"):
                content = content[:-2]
            header_text = raw_headers.decode("utf-8", "replace")
            name_match = re.search(r'name="([^"]*)"', header_text)
            if not name_match:
                continue
            field = name_match.group(1)
            file_match = re.search(r'filename="([^"]*)"', header_text)
            if file_match:
                filename = file_match.group(1)
                if filename:
                    self.files.append(UploadedFile(field, os.path.basename(filename), content))
            else:
                data[field] = content.decode("utf-8", "replace")
        return data

    def get(self, name: str, default=None):
        """按 query -> form 的顺序取值。"""
        if name in self.query:
            return self.query[name]
        value = self.form.get(name, default)
        return value

    def get_int(self, name: str, default: int = 0) -> int:
        value = self.get(name)
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            return default

    def get_list(self, name: str) -> list:
        value = self.get(name)
        if value is None:
            return []
        if isinstance(value, list):
            return value
        return [value]

    @property
    def json_body(self) -> dict:
        return self.form if isinstance(self.form, dict) else {}

    @property
    def cookie(self) -> SimpleCookie:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("cookie", ""))
        except Exception:
            pass
        return cookie

    @property
    def base_url(self) -> str:
        """用于生成二维码中的绝对链接，自动识别局域网 IP 或反向代理域名。"""
        host = self.headers.get("x-forwarded-host") or self.headers.get("host") or "127.0.0.1"
        scheme = self.headers.get("x-forwarded-proto") or "http"
        return "%s://%s" % (scheme, host)

    def is_ajax(self) -> bool:
        return "application/json" in self.headers.get("content-type", "") or \
            self.headers.get("x-requested-with") == "fetch"


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
class Route:
    def __init__(self, method: str, pattern: str, handler, login_required: bool):
        self.method = method.upper()
        self.pattern = pattern
        self.handler = handler
        self.login_required = login_required
        regex, converters = _compile_pattern(pattern)
        self.regex = re.compile(regex)
        self.converters = converters

    def match(self, path: str):
        matched = self.regex.match(path)
        if not matched:
            return None
        params = {}
        for key, value in matched.groupdict().items():
            converter = self.converters.get(key)
            params[key] = int(value) if converter == "int" else value
        return params


def _compile_pattern(pattern: str):
    converters = {}
    output, index = ["^"], 0
    for matched in re.finditer(r"<(?:(int|path):)?([a-zA-Z_][a-zA-Z0-9_]*)>", pattern):
        output.append(re.escape(pattern[index:matched.start()]))
        converter = matched.group(1) or "str"
        name = matched.group(2)
        converters[name] = converter
        if converter == "int":
            output.append(r"(?P<%s>\d+)" % name)
        elif converter == "path":
            output.append(r"(?P<%s>.+)" % name)
        else:
            output.append(r"(?P<%s>[^/]+)" % name)
        index = matched.end()
    output.append(re.escape(pattern[index:]))
    output.append("$")
    return "".join(output), converters


class Router:
    def __init__(self):
        self.routes = []

    def add(self, method: str, pattern: str, handler, login_required=None) -> None:
        if login_required is None:
            login_required = pattern.startswith("/admin") or pattern.startswith("/api/admin")
        self.routes.append(Route(method, pattern, handler, login_required))

    def get(self, pattern: str, handler, login_required=None) -> None:
        self.add("GET", pattern, handler, login_required)

    def post(self, pattern: str, handler, login_required=None) -> None:
        self.add("POST", pattern, handler, login_required)

    def dispatch(self, request: Request) -> Response:
        allowed = []
        for route in self.routes:
            params = route.match(request.path)
            if params is None:
                continue
            if route.method != request.method:
                allowed.append(route.method)
                continue
            request.params = params
            if route.login_required and not request.session:
                if request.path.startswith("/api/"):
                    return Response.json({"code": 401, "message": "登录已过期，请重新登录"}, 401)
                return Response.redirect("/admin/login?next=" + quote(request.path))
            return route.handler(request, **params)
        if allowed:
            return Response("405 方法不被允许", status=405, content_type="text/plain; charset=utf-8")
        return Response.not_found("您访问的页面不存在")


router = Router()


# ---------------------------------------------------------------------------
# 服务
# ---------------------------------------------------------------------------
class App:
    def __init__(self):
        self.env = get_env()
        self.router = router

    # ---------------------------------------------------------------- 渲染
    def render(self, name: str, **context) -> Response:
        return Response.html(self.env.render(name, context))

    # ---------------------------------------------------------------- 入口
    def handle(self, request: Request) -> Response:
        token = request.cookie.get(config.SESSION_COOKIE)
        if token:
            request.session = auth.read_token(token.value)
        if request.path.startswith("/static/"):
            return self.static(request.path)
        try:
            return self.router.dispatch(request)
        except Exception:
            detail = traceback.format_exc()
            self.log_error(detail)
            if request.path.startswith("/api/"):
                return Response.json({"code": 500, "message": "服务器内部错误"}, 500)
            return Response(_error_page(500, "服务器内部错误，请稍后重试"), status=500)

    def static(self, path: str) -> Response:
        relative = os.path.normpath(path[len("/static/"):]).replace("\\", "/")
        if relative.startswith("..") or os.path.isabs(relative):
            return Response.not_found()
        full = os.path.join(config.STATIC_DIR, relative)
        if not os.path.isfile(full):
            return Response.not_found("静态资源不存在")
        content_type = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript",):
            content_type += "; charset=utf-8"
        with open(full, "rb") as fp:
            data = fp.read()
        return Response(data, content_type=content_type,
                        headers={"Cache-Control": "no-cache"})

    def log_error(self, detail: str) -> None:
        sys.stderr.write(detail + "\n")
        try:
            os.makedirs(os.path.dirname(config.LOG_PATH), exist_ok=True)
            with open(config.LOG_PATH, "a", encoding="utf-8") as fp:
                fp.write("\n===== %s =====\n%s\n" % (datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S"), detail))
        except OSError:
            pass


app = App()


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "ActivityServer/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):        # 精简访问日志
        sys.stdout.write("[%s] %s\n" % (datetime.now().strftime("%H:%M:%S"), fmt % args))

    # ---------------------------------------------------------------- 各方法
    def do_GET(self):
        self._handle()

    def do_POST(self):
        self._handle()

    def do_PUT(self):
        self._handle()

    def do_DELETE(self):
        self._handle()

    def do_HEAD(self):
        self._handle(head=True)

    def _handle(self, head: bool = False):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        request = Request(self.command, self.path, dict(self.headers), body,
                          client=self.client_address[0])
        response = app.handle(request)
        payload = response.body
        self.send_response(response.status)
        for key, value in response.headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        for cookie in response.cookies:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        if not head and payload:
            self.wfile.write(payload)


def local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        address = sock.getsockname()[0]
        sock.close()
        return address
    except OSError:
        return "127.0.0.1"


def serve(host: str = None, port: int = None) -> None:
    host = host or config.HOST
    port = port or config.PORT
    server = ThreadingHTTPServer((host, port), RequestHandler)
    server.daemon_threads = True
    banner = [
        "=" * 62,
        "  高校学生活动全流程管理系统  已启动（Ctrl+C 停止）",
        "=" * 62,
        "  本机访问：   http://127.0.0.1:%d/" % port,
        "  局域网访问： http://%s:%d/   （手机扫二维码请用此地址）" % (local_ip(), port),
        "  管理端登录： admin / admin123      演示账号：teacher / teacher123",
        "=" * 62,
    ]
    print("\n".join(banner))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    finally:
        server.server_close()

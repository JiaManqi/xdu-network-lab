# -*- coding: utf-8 -*-
"""轻量模板引擎（约 170 行），支持变量、条件、循环、包含与转义。

语法
----
{{ expression }}                输出（默认做 HTML 转义，|safe 关闭转义）
{% if expr %} ... {% elif %} ... {% else %} ... {% endif %}
{% for item in items %} ... {% endfor %}
{% set name = expr %}
{% include "admin/layout_head.html" %}
{# 注释 #}

实现方式与 Jinja2 类似：首次渲染时把模板编译成 Python 函数并缓存。
表达式在渲染上下文字典与函数局部变量（循环变量）合并后的命名空间中求值，
因此既可以用上下文变量，也可以使用 for 循环定义的变量。
"""

import os
import re
import threading

_TOKEN_RE = re.compile(r"({{.*?}}|{%.*?%}|{#.*?#})", re.S)

_SAFE_GLOBALS = {
    "__builtins__": {},
    "len": len, "str": str, "int": int, "float": float, "bool": bool,
    "enumerate": enumerate, "zip": zip, "range": range, "sorted": sorted,
    "any": any, "all": all, "sum": sum, "abs": abs, "min": min, "max": max,
    "list": list, "dict": dict, "set": set, "round": round, "repr": repr,
}

_RESERVED = {"ctx", "esc", "_out", "_a", "_v", "_e"}


class _Scope(dict):
    """模板作用域：未定义的变量返回空字符串，模板里可直接写 {% if x %}。"""

    def __missing__(self, key):
        return ""


class TemplateError(Exception):
    pass


def evaluate(expression: str, context: dict, frame: dict):
    scope = _Scope(_SAFE_GLOBALS)
    scope.pop("__builtins__", None)
    scope.update(context)
    scope.update({k: v for k, v in frame.items() if k not in _RESERVED})
    try:
        return eval(expression, _SAFE_GLOBALS, scope)     # noqa: S307 - 模板由项目自身维护
    except Exception as exc:
        raise TemplateError("模板表达式错误：%s（%s）" % (expression, exc))


class _Compiler:
    def __init__(self, env: "Environment"):
        self.env = env
        self.depth = 0
        self.lines = []
        self.blocks = []

    def emit(self, line: str) -> None:
        self.lines.append("    " * (self.depth + 1) + line)

    def compile(self, source: str, name: str) -> str:
        for part in _TOKEN_RE.split(source):
            if not part:
                continue
            if part.startswith("{#"):
                continue
            if part.startswith("{{"):
                self._output(part[2:-2].strip())
            elif part.startswith("{%"):
                self._statement(part[2:-2].strip(), name)
            else:
                self.emit("_a(%r)" % part)
        if self.blocks:
            raise TemplateError("模板 %s 存在未闭合的语句块：%s" % (name, self.blocks))
        return "\n".join(self.lines)

    def _expr(self, expression: str) -> str:
        return "_e(%r, ctx, locals())" % expression

    def _output(self, expression: str) -> None:
        if not expression:
            return
        if expression.endswith("|safe"):
            self.emit("_a('' if (_v := %s) is None else str(_v))"
                      % self._expr(expression[:-5].strip()))
        else:
            self.emit("_a(esc(%s))" % self._expr(expression))

    def _statement(self, statement: str, name: str) -> None:
        keyword, _, rest = statement.partition(" ")
        rest = rest.strip()
        if keyword == "if":
            self.emit("if %s:" % self._expr(rest))
            self.depth += 1
            self.blocks.append("if")
        elif keyword == "elif":
            if not self.blocks or self.blocks[-1] != "if":
                raise TemplateError("%s 中 elif 位置错误" % name)
            self.depth -= 1
            self.emit("elif %s:" % self._expr(rest))
            self.depth += 1
        elif keyword == "else":
            if not self.blocks or self.blocks[-1] not in ("if", "for"):
                raise TemplateError("%s 中 else 位置错误" % name)
            self.depth -= 1
            self.emit("else:")
            self.depth += 1
        elif keyword in ("endif", "endfor"):
            if not self.blocks:
                raise TemplateError("%s 中 %s 多余" % (name, keyword))
            expected = "if" if keyword == "endif" else "for"
            if self.blocks.pop() != expected:
                raise TemplateError("%s 中 %s 与起始语句不匹配" % (name, keyword))
            self.depth -= 1
        elif keyword == "for":
            target, _, iterable = rest.partition(" in ")
            if not iterable:
                raise TemplateError("%s 中 for 语句缺少 in" % name)
            self.emit("for %s in %s:" % (target.strip(), self._expr(iterable.strip())))
            self.depth += 1
            self.blocks.append("for")
        elif keyword == "set":
            target, _, value = rest.partition("=")
            self.emit("%s = %s" % (target.strip(), self._expr(value.strip())))
        elif keyword == "include":
            target = rest.strip().strip("'\"")
            snippet = self.env.source(target)
            nested = _Compiler(self.env)
            nested.depth = self.depth
            self.lines.append(nested.compile(snippet, target))
        else:
            raise TemplateError("%s 中出现不支持的语句：%s" % (name, statement))


class Environment:
    def __init__(self, root: str):
        self.root = root
        self._cache = {}
        self._lock = threading.Lock()

    def source(self, name: str) -> str:
        path = os.path.join(self.root, name)
        with open(path, "r", encoding="utf-8") as fp:
            return fp.read()

    def _load(self, name: str):
        path = os.path.join(self.root, name)
        mtime = os.path.getmtime(path)
        cached = self._cache.get(name)
        if cached and cached[0] == mtime:
            return cached[1]
        body = _Compiler(self).compile(self.source(name), name)
        source = ("def _render(ctx, esc, _e):\n"
                  "    _out = []\n"
                  "    _a = _out.append\n"
                  + body + "\n"
                  "    return ''.join(_out)\n")
        namespace = {}
        exec(compile(source, "<template:%s>" % name, "exec"), namespace)   # noqa: S102
        function = namespace["_render"]
        with self._lock:
            self._cache[name] = (mtime, function)
        return function

    def render(self, name: str, context: dict) -> str:
        return self._load(name)(context, _escape, evaluate)


def _escape(value) -> str:
    if value is None:
        return ""
    text = str(value)
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


env = None


def get_env(root: str = None) -> Environment:
    global env
    if env is None:
        import config
        env = Environment(root or config.TEMPLATE_DIR)
    return env

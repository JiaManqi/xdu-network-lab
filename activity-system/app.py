# -*- coding: utf-8 -*-
"""高校学生活动全流程管理系统 —— 程序入口。

运行方式：
    python app.py                 默认 8000 端口，自动初始化数据库与演示数据
    python app.py --port 9000     指定端口
    python app.py --seed-only     只初始化数据库与演示数据
    python app.py --reset         清空并重建演示数据后启动

启动后浏览器访问 http://127.0.0.1:8000/ （手机扫码请使用控制台输出的局域网地址）。
"""

import os
import sys
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import config                                     # noqa: E402
from core.db import get_db                        # noqa: E402
from core.http import serve                       # noqa: E402
from database.seed import seed                    # noqa: E402
from web.routes import register                   # noqa: E402
import core.http as http_module                   # noqa: E402


def bootstrap(reset: bool = False) -> None:
    db = get_db()
    db.init_schema()
    seed(force=reset)


def main() -> int:
    args = sys.argv[1:]
    port = config.PORT
    open_browser = "--no-browser" not in args
    if "--port" in args:
        port = int(args[args.index("--port") + 1])
    reset = "--reset" in args

    register(http_module.router)
    bootstrap(reset=reset)

    db = get_db()
    print("数据库：%s" % db.path)
    print("数据表：%s" % "、".join(db.table_names()))

    if "--seed-only" in args:
        print("演示数据已就绪，未启动服务。")
        return 0

    if open_browser:
        webbrowser.open("http://127.0.0.1:%d/" % port)
    serve(port=port)
    return 0


if __name__ == "__main__":
    sys.exit(main())

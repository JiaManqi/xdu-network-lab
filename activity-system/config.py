# -*- coding: utf-8 -*-
"""全局配置：路径、端口、安全参数。"""

import os
import secrets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "activity.db")
LOG_PATH = os.path.join(DATA_DIR, "error.log")
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")

HOST = os.environ.get("ACTIVITY_HOST", "0.0.0.0")
PORT = int(os.environ.get("ACTIVITY_PORT", "8000"))

# 会话有效期（秒）
SESSION_TTL = 8 * 3600

# 签到时间窗：活动开始前 30 分钟 ~ 活动结束后 30 分钟（分钟）
SIGN_WINDOW_BEFORE_MIN = 30
SIGN_WINDOW_AFTER_MIN = 30

# 动态二维码令牌有效期（秒）
DYNAMIC_TOKEN_TTL = 30

# 默认签到半径（米）
DEFAULT_GEO_RADIUS = 500

SESSION_COOKIE = "activity_session"
MAX_UPLOAD_SIZE = 10 * 1024 * 1024

# 本地演示/自动化截图用的免密登录开关，默认关闭；
# 仅当环境变量 ACTIVITY_DEMO_LOGIN=1 时 /demo/login 才可用，正式部署请勿开启。
DEMO_LOGIN = os.environ.get("ACTIVITY_DEMO_LOGIN") == "1"


def _load_secret() -> str:
    """会话签名密钥：首次运行随机生成并保存，避免重启后会话失效。"""
    env = os.environ.get("ACTIVITY_SECRET")
    if env:
        return env
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, "secret.key")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fp:
            value = fp.read().strip()
        if value:
            return value
    value = secrets.token_hex(32)
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(value)
    return value


SECRET_KEY = _load_secret()

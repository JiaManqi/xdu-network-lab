# -*- coding: utf-8 -*-
"""认证：密码散列、会话签名与登录失败锁定。

- 口令使用 PBKDF2-HMAC-SHA256 + 随机盐，数据库中不保存明文；
- 会话令牌 = base64(json) + "." + HMAC-SHA256 签名，防篡改；浏览器只保存该令牌；
- 同一账号连续 5 次登录失败后锁定 60 秒，抵御口令暴力枚举。
"""

import base64
import hashlib
import hmac
import json
import os
import threading
import time

import config

_ITERATIONS = 120000
_LOCK = threading.Lock()
_FAILURES = {}          # username -> (次数, 最后一次失败时间)
_MAX_FAILURES = 5
_LOCK_SECONDS = 60


# ------------------------------------------------------------------ 口令散列
def hash_password(password: str, salt: str = None) -> str:
    salt = salt or os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt), _ITERATIONS).hex()
    return "pbkdf2_sha256$%d$%s$%s" % (_ITERATIONS, salt, digest)


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, digest = stored.split("$")
    except (ValueError, AttributeError):
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    computed = hashlib.pbkdf2_hmac("sha256", (password or "").encode("utf-8"),
                                   bytes.fromhex(salt), int(iterations)).hex()
    return hmac.compare_digest(computed, digest)


# ------------------------------------------------------------------ 会话令牌
def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def create_token(payload: dict) -> str:
    payload = dict(payload)
    payload["exp"] = int(time.time()) + config.SESSION_TTL
    body = _b64encode(json.dumps(payload, ensure_ascii=False,
                                 separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(config.SECRET_KEY.encode("utf-8"), body.encode("ascii"),
                         hashlib.sha256).hexdigest()
    return body + "." + signature


def read_token(token: str):
    if not token or "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    expected = hmac.new(config.SECRET_KEY.encode("utf-8"), body.encode("ascii"),
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_b64decode(body).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


# ------------------------------------------------------------------ 登录锁定
def is_locked(username: str) -> bool:
    with _LOCK:
        item = _FAILURES.get(username)
        if not item:
            return False
        count, last = item
        if count < _MAX_FAILURES:
            return False
        if time.time() - last > _LOCK_SECONDS:
            _FAILURES.pop(username, None)
            return False
        return True


def lock_remaining(username: str) -> int:
    with _LOCK:
        item = _FAILURES.get(username)
        if not item:
            return 0
        return max(0, int(_LOCK_SECONDS - (time.time() - item[1])))


def record_failure(username: str) -> None:
    with _LOCK:
        count, _ = _FAILURES.get(username, (0, 0))
        _FAILURES[username] = (count + 1, time.time())


def clear_failures(username: str) -> None:
    with _LOCK:
        _FAILURES.pop(username, None)

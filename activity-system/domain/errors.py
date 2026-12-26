# -*- coding: utf-8 -*-
"""业务异常：携带错误码与面向用户的提示语，由接口层统一转换为响应。"""


class BizError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, extra: dict = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.extra = extra or {}

    def to_dict(self) -> dict:
        data = {"code": self.code, "message": self.message}
        data.update(self.extra)
        return data

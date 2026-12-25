"""异常与错误处理定义。

该模块统一定义：
- 业务异常类型
- FastAPI 全局异常处理器（业务异常、参数校验异常、兜底异常）
"""

from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status


class AppException(Exception):
    """应用层业务异常，向外暴露稳定的错误码与错误信息。

    Args:
        status_code: HTTP 状态码。
        code: 稳定的机器可读错误码。
        message: 面向用户的错误信息。
        detail: 可选的错误详情载荷（用于定位或展示）。
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        detail: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.detail = detail


async def app_exception_handler(_: Request, exc: AppException) -> JSONResponse:
    """将业务异常转换为统一的 JSON 响应。"""
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message, "detail": exc.detail},
    )


async def validation_exception_handler(
    _: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """将参数校验异常转换为统一的 JSON 响应。"""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "code": "VALIDATION_ERROR",
            "message": "请求参数校验失败",
            "detail": exc.errors(),
        },
    )


async def unexpected_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    """兜底异常处理，避免向客户端泄漏原始堆栈信息。"""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "code": "INTERNAL_SERVER_ERROR",
            "message": "服务器内部异常",
            "detail": str(exc),
        },
    )

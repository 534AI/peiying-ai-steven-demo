"""全局异常处理器：把所有异常统一成 design.md §7.2 的错误信封。"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.common.schemas import ErrorDetail, RequestMeta, new_request_id


def _envelope(code: str, message: str, details: dict | None = None, request_id: str | None = None) -> dict:
    return {
        "error": ErrorDetail(code=code, message=message, details=details or {}).model_dump(),
        "meta": RequestMeta(request_id=request_id or new_request_id()).model_dump(),
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        code = "AUTH_ERROR" if exc.status_code in (401, 403) else "HTTP_ERROR"
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(code, str(exc.detail)),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content=_envelope("VALIDATION_ERROR", "请检查输入内容", details=exc.errors()),
        )

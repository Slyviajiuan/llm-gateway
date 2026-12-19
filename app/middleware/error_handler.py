"""统一异常处理：对外返回标准错误结构，内部记录日志。"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..billing.quota import QuotaExceeded
from ..gateway.circuit_breaker import CircuitOpenError
from ..gateway.retry import RetryError
from ..observability import log_event


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            {
                "error": {
                    "message": "请求参数校验失败",
                    "type": "invalid_request",
                    "code": "validation_error",
                    "detail": exc.errors()[:5],
                }
            },
            status_code=400,
        )

    @app.exception_handler(QuotaExceeded)
    async def quota_handler(request: Request, exc: QuotaExceeded):
        return JSONResponse(
            {"error": {"message": str(exc), "type": "quota_exceeded", "code": 402}},
            status_code=402,
        )

    @app.exception_handler(CircuitOpenError)
    async def circuit_handler(request: Request, exc: CircuitOpenError):
        return JSONResponse(
            {"error": {"message": str(exc), "type": "circuit_open", "code": 503}},
            status_code=503,
        )

    @app.exception_handler(RetryError)
    async def retry_handler(request: Request, exc: RetryError):
        return JSONResponse(
            {"error": {"message": str(exc), "type": "upstream_error", "code": 502}},
            status_code=502,
        )

    @app.exception_handler(Exception)
    async def generic_handler(request: Request, exc: Exception):
        log_event("unhandled_error", error=str(exc), path=request.url.path)
        return JSONResponse(
            {"error": {"message": "服务内部错误", "type": "internal_error", "code": 500}},
            status_code=500,
        )

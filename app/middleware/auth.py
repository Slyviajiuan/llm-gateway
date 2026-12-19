"""API Key 鉴权：识别租户，设置 request.state。"""
from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from ..config import Settings, get_settings


class AuthMiddleware(BaseHTTPMiddleware):
    PUBLIC_PATHS = {
        "/healthz", "/readyz", "/metrics", "/docs", "/openapi.json", "/redoc",
        "/v1/healthz", "/v1/readyz", "/v1/metrics",
    }

    def __init__(self, app, settings: Settings | None = None) -> None:
        super().__init__(app)
        self.settings = settings or get_settings()

    async def dispatch(self, request: Request, call_next):
        if request.url.path in self.PUBLIC_PATHS or request.url.path.startswith("/docs"):
            return await call_next(request)
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            return JSONResponse(
                {"error": {"message": "缺少 Bearer token", "type": "auth_error"}},
                status_code=401,
            )
        key = auth[7:].strip()
        if self.settings.mock_upstream:
            tenant = key  # mock 模式任意 key 通过
        elif key not in self.settings.valid_api_keys:
            return JSONResponse(
                {"error": {"message": "无效 API Key", "type": "auth_error"}},
                status_code=401,
            )
        else:
            tenant = key[:8]
        request.state.tenant = tenant
        request.state.api_key = key
        return await call_next(request)

"""FastAPI 入口：生命周期、中间件、路由注册。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .api import v1_router
from .config import get_settings
from .gateway.service import get_gateway_service
from .middleware import (
    AuthMiddleware,
    RateLimitMiddleware,
    TracingMiddleware,
    install_error_handlers,
)
from .observability import get_logger, log_event

settings = get_settings()
logger = get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    service = get_gateway_service()
    log_event(
        "gateway_started",
        mock_upstream=settings.mock_upstream,
        models=[m.name for m in service.router.models],
        cache_backend=settings.cache_backend,
        rate_limit_backend=settings.rate_limit_backend,
    )
    yield
    await service.aclose()
    log_event("gateway_stopped")


app = FastAPI(
    title="LLM Gateway",
    version="0.1.0",
    description="统一对接多家 LLM 的生产级网关：路由 / 熔断 / 缓存 / 计费 / 可观测",
    lifespan=lifespan,
    debug=settings.debug,
)

# Starlette 后添加的中间件在最外层：Auth → RateLimit → Tracing → 路由
# 必须先鉴权识别租户，限流才能按租户维度计数
app.add_middleware(TracingMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(AuthMiddleware)

install_error_handlers(app)
app.include_router(v1_router)


@app.get("/metrics", include_in_schema=False)
async def root_metrics():
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)

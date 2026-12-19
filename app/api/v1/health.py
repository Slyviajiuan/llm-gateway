"""健康检查、Prometheus 指标、运营统计。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from ...gateway.service import GatewayService
from ..deps import get_service

router = APIRouter()


@router.get("/healthz", tags=["ops"], include_in_schema=False)
async def healthz():
    return {"status": "ok"}


@router.get("/readyz", tags=["ops"], include_in_schema=False)
async def readyz(service: GatewayService = Depends(get_service)):
    return {
        "status": "ready",
        "models": [m.name for m in service.router.models],
        "circuits": {m: service.breaker.state_of(m) for m in service.router._by_name},
    }


@router.get("/metrics", tags=["ops"], include_in_schema=False)
async def metrics():
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/stats", tags=["ops"])
async def stats(service: GatewayService = Depends(get_service)):
    return service.stats()

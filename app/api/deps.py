"""API 依赖注入。"""
from __future__ import annotations

from fastapi import Request

from ..gateway.service import GatewayService, get_gateway_service


def get_tenant(request: Request) -> str:
    return getattr(request.state, "tenant", "anonymous")


def get_service() -> GatewayService:
    return get_gateway_service()

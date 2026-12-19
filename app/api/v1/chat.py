"""主接口：/v1/chat/completions，OpenAI 兼容。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from ...gateway.service import GatewayService
from ...schemas.request import ChatRequest
from ...schemas.response import ChatResponse
from ..deps import get_service, get_tenant

router = APIRouter()


@router.post("/chat/completions", response_model=ChatResponse, tags=["chat"])
async def chat_completions(
    body: ChatRequest,
    request: Request,
    service: GatewayService = Depends(get_service),
    tenant: str = Depends(get_tenant),
):
    return await service.chat(body, request, tenant)

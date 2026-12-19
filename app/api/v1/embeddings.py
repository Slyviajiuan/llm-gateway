"""Embeddings 接口：语义缓存/检索复用。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ...gateway.service import GatewayService
from ...schemas.request import EmbeddingRequest
from ...schemas.response import EmbeddingResponse
from ..deps import get_service, get_tenant

router = APIRouter()


@router.post("/embeddings", response_model=EmbeddingResponse, tags=["embeddings"])
async def embeddings(
    body: EmbeddingRequest,
    service: GatewayService = Depends(get_service),
    tenant: str = Depends(get_tenant),
):
    return await service.embed(body, tenant)

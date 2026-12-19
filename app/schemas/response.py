"""响应模型：OpenAI 兼容结构 + 网关元数据。"""
from __future__ import annotations

import time
from typing import Any, Literal

from pydantic import BaseModel, Field


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    # 缓存命中时 token 计为 0 成本，单独标记
    cache_hit: bool = False


class MessageOut(BaseModel):
    role: Literal["assistant"] = "assistant"
    content: str
    tool_calls: list[dict[str, Any]] | None = None


class Choice(BaseModel):
    index: int = 0
    message: MessageOut
    finish_reason: Literal["stop", "length", "tool_calls", None] = "stop"


class GatewayMeta(BaseModel):
    """网关侧元信息，便于调用方观测用了哪个模型、是否缓存命中。"""
    resolved_model: str
    provider: str
    strategy: str
    cache: Literal["exact", "semantic", "miss"] = "miss"
    cost_usd: float = 0.0
    latency_ms: int = 0
    request_id: str = ""
    fallback_used: bool = False


class ChatResponse(BaseModel):
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str
    choices: list[Choice]
    usage: Usage
    gateway: GatewayMeta


class ChatChunkDelta(BaseModel):
    role: Literal["assistant"] | None = None
    content: str | None = None


class ChatChunk(BaseModel):
    """SSE 流式 chunk。"""
    id: str
    object: Literal["chat.completion.chunk"] = "chat.completion.chunk"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str
    choices: list[dict[str, Any]]
    usage: Usage | None = None
    gateway: GatewayMeta | None = None


class EmbeddingData(BaseModel):
    object: str = "embedding"
    index: int
    embedding: list[float]


class EmbeddingResponse(BaseModel):
    object: str = "list"
    model: str
    data: list[EmbeddingData]
    usage: Usage


class ErrorDetail(BaseModel):
    message: str
    type: str
    code: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
    gateway: GatewayMeta | None = None

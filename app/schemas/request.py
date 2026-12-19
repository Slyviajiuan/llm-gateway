"""请求模型：兼容 OpenAI /v1/chat/completions 协议 + 网关扩展字段。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class Message(BaseModel):
    role: Literal["system", "user", "assistant", "tool"] = "user"
    content: str | list[dict[str, Any]] = ""
    name: str | None = None
    tool_call_id: str | None = None


class GatewayModel(BaseModel):
    """网关路由扩展：调用方可指定偏好，不指定则由路由策略决定。"""
    prefer: str | None = Field(default=None, description="优先模型名")
    strategy: Literal["cost", "latency", "balanced", None] = Field(
        default=None, description="本次请求覆盖全局路由策略"
    )
    allow_fallback: bool = Field(default=True, description="主模型失败时是否允许降级")


class ChatRequest(BaseModel):
    model: str = Field(default="auto", description="模型名；auto 表示由网关路由")
    messages: list[Message] = Field(..., min_length=1)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)
    stream: bool = False
    response_format: dict[str, Any] | None = None
    tools: list[dict[str, Any]] | None = None
    user: str | None = Field(default=None, description="终端用户标识，用于缓存隔离")
    gateway: GatewayModel = Field(default_factory=GatewayModel)

    @field_validator("messages")
    @classmethod
    def non_empty_content(cls, v: list[Message]) -> list[Message]:
        for m in v:
            if m.content == "" or m.content == []:
                raise ValueError("message.content 不能为空")
        return v

    @model_validator(mode="after")
    def check_stream_format(self) -> "ChatRequest":
        # 流式 + 结构化输出在某些上游不支持，这里仅提示策略，交由适配器处理
        return self

    def cache_messages(self) -> list[dict[str, Any]]:
        return [m.model_dump(exclude_none=True) for m in self.messages]


class EmbeddingRequest(BaseModel):
    model: str = "auto"
    input: str | list[str] = Field(..., min_length=1)
    user: str | None = None

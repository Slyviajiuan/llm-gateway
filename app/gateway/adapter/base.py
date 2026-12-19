"""统一抽象：所有上游适配器实现同一接口，网关核心不感知厂商差异。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from ...schemas.request import ChatRequest


@dataclass
class ModelSpec:
    """模型清单中的一项，来自 configs/models.yaml。"""
    name: str
    provider: str
    capabilities: list[str] = field(default_factory=list)
    cost_input_per_mtok: float = 0.0
    cost_output_per_mtok: float = 0.0
    context_window: int = 4096
    weight: float = 1.0
    avg_latency_ms: int = 500

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ModelSpec":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class CompletionResult:
    content: str
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str = "stop"
    tool_calls: list[dict[str, Any]] | None = None
    raw: dict[str, Any] | None = None


@dataclass
class StreamChunk:
    delta: str
    finish_reason: str | None = None
    usage: tuple[int, int] | None = None  # (prompt, completion)


class BaseAdapter(ABC):
    provider: str = "base"

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs

    @abstractmethod
    async def complete(self, model: str, request: ChatRequest) -> CompletionResult:
        """非流式补全。"""

    @abstractmethod
    def stream(
        self, model: str, request: ChatRequest
    ) -> AsyncIterator[StreamChunk]:
        """流式补全，逐 chunk 产出。"""

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError(f"{self.provider} 不支持 embeddings")

    def supports(self, capability: str) -> bool:
        return True  # 由 router 基于 ModelSpec.capabilities 判断

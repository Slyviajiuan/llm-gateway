"""Mock 适配器：本地零成本压测，模拟真实延迟与 token 分布。"""
from __future__ import annotations

import asyncio
import hashlib
from typing import AsyncIterator

from ...schemas.request import ChatRequest
from .base import BaseAdapter, CompletionResult, StreamChunk


class MockAdapter(BaseAdapter):
    provider = "mock"

    def __init__(self, latency_ms: int = 200, **kwargs) -> None:
        super().__init__(**kwargs)
        self.latency_ms = latency_ms

    def _reply(self, model: str, request: ChatRequest) -> str:
        # 确定性回复：相同 messages → 相同内容，便于验证缓存命中
        last = request.messages[-1]
        content = last.content if isinstance(last.content, str) else str(last.content)
        digest = hashlib.md5(content.encode("utf-8")).hexdigest()[:8]
        return f"[mock:{model}] 已收到你的消息。摘要={digest}。这是一条用于压测的确定性回复。"

    async def complete(self, model: str, request: ChatRequest) -> CompletionResult:
        if self.latency_ms:
            await asyncio.sleep(self.latency_ms / 1000)
        text = self._reply(model, request)
        prompt_tokens = max(1, len(str(request.messages[-1].content)) // 2)
        completion_tokens = max(1, len(text) // 2)
        return CompletionResult(
            content=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            finish_reason="stop",
        )

    async def stream(self, model: str, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        text = self._reply(model, request)
        # 首 token 前模拟网络+prefill 延迟
        if self.latency_ms:
            await asyncio.sleep(self.latency_ms / 1000 / 2)
        words = text.split(" ")
        for i, w in enumerate(words):
            yield StreamChunk(
                delta=w + (" " if i < len(words) - 1 else ""),
                finish_reason=None,
            )
            await asyncio.sleep(0.005)  # 模拟 decode 间隔
        yield StreamChunk(
            delta="",
            finish_reason="stop",
            usage=(max(1, len(text) // 3), len(words)),
        )

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        """轻量确定性向量：字符 n-gram 哈希，用于语义缓存，不依赖外部服务。"""
        dim = 64
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * dim
            normalized = "".join(text.lower().split())
            for i in range(len(normalized)):
                for n in (1, 2, 3):
                    gram = normalized[i:i + n]
                    if len(gram) < n:
                        continue
                    h = int(hashlib.md5(gram.encode("utf-8")).hexdigest(), 16) % dim
                    vec[h] += 1.0
            norm = sum(x * x for x in vec) ** 0.5 or 1.0
            out.append([x / norm for x in vec])
        return out

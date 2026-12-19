"""语义缓存：相似问题命中，阈值过滤防误命中。"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from functools import lru_cache

from ..config import Settings, get_settings
from ..gateway.adapter.base import BaseAdapter
from ..schemas.request import ChatRequest


@dataclass
class SemEntry:
    embedding: list[float]
    key: str
    value: dict
    expires_at: float


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class SemanticCache:
    def __init__(self, settings: Settings, embedder: BaseAdapter) -> None:
        self.enabled = settings.semantic_cache_enabled
        self.threshold = settings.semantic_threshold
        self.ttl = settings.cache_ttl_seconds
        self.embedder = embedder
        self._entries: list[SemEntry] = []
        self._lock = asyncio.Lock()

    async def get(self, request: ChatRequest) -> tuple[dict | None, str | None]:
        """返回 (命中值, 命中key)。未命中返回 (None, None)。"""
        if not self.enabled:
            return None, None
        text = self._text(request)
        if not text:
            return None, None
        qvec = (await self.embedder.embed("mock", [text]))[0]
        best: tuple[float, SemEntry] | None = None
        now = time.monotonic()
        for entry in self._entries:
            if entry.expires_at <= now:
                continue
            score = cosine(qvec, entry.embedding)
            if best is None or score > best[0]:
                best = (score, entry)
        if best and best[0] >= self.threshold:
            return best[1].value, best[1].key
        return None, None

    async def put(self, request: ChatRequest, value: dict) -> None:
        if not self.enabled:
            return
        text = self._text(request)
        if not text:
            return
        vec = (await self.embedder.embed("mock", [text]))[0]
        async with self._lock:
            self._entries.append(
                SemEntry(
                    embedding=vec,
                    key="",
                    value=value,
                    expires_at=time.monotonic() + self.ttl,
                )
            )
            # 简单容量上限，防止无限增长
            if len(self._entries) > 1000:
                self._entries = self._entries[-500:]

    @staticmethod
    def _text(request: ChatRequest) -> str:
        parts = []
        for m in request.messages:
            if m.role in ("user", "system") and isinstance(m.content, str):
                parts.append(m.content)
        return " ".join(parts)


@lru_cache
def get_semantic_cache(embedder: BaseAdapter) -> SemanticCache:
    return SemanticCache(get_settings(), embedder)

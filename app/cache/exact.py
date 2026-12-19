"""精确缓存：内存 / Redis 双后端，TTL 过期。"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from functools import lru_cache

from ..config import Settings, get_settings
from ..schemas.response import ChatResponse


@dataclass
class Entry:
    value: dict
    expires_at: float


class ExactCache:
    def __init__(self, settings: Settings) -> None:
        self.backend = settings.cache_backend
        self.ttl = settings.cache_ttl_seconds
        self._store: dict[str, Entry] = {}
        self._lock = asyncio.Lock()
        self._redis = None
        if self.backend == "redis":
            import redis.asyncio as ar
            self._redis = ar.from_url(settings.redis_url, decode_responses=True)

    async def get(self, key: str) -> dict | None:
        if self._redis:
            raw = await self._redis.get(key)
            if raw:
                import orjson
                return orjson.loads(raw)
            return None
        entry = self._store.get(key)
        if entry and entry.expires_at > time.monotonic():
            return entry.value
        if entry:
            self._store.pop(key, None)
        return None

    async def set(self, key: str, value: dict) -> None:
        if self._redis:
            import orjson
            await self._redis.setex(key, self.ttl, orjson.dumps(value).decode())
            return
        async with self._lock:
            self._store[key] = Entry(value=value, expires_at=time.monotonic() + self.ttl)

    async def aclose(self) -> None:
        if self._redis:
            await self._redis.aclose()


@lru_cache
def get_exact_cache() -> ExactCache:
    return ExactCache(get_settings())

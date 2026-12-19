"""限流：令牌桶，内存/Redis 双后端，按租户维度。"""
from __future__ import annotations

import asyncio
import time
from functools import lru_cache

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from ..config import Settings, get_settings
from ..observability.metrics import get_metrics

LUA_TOKEN_BUCKET = """
local key = KEYS[1]
local rate = tonumber(ARGV[1])
local burst = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local data = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(data[1]) or burst
local ts = tonumber(data[2]) or now
local dt = math.max(0, now - ts)
tokens = math.min(burst, tokens + dt * rate)
local allowed = 0
if tokens >= 1 then
  tokens = tokens - 1
  allowed = 1
end
redis.call('HMSET', key, 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', key, 120)
return allowed
"""


class TokenBucket:
    def __init__(self, rate_per_sec: float, burst: int) -> None:
        self.rate = rate_per_sec
        self.burst = burst
        self.tokens = float(burst)
        self.ts = time.monotonic()
        self.lock = asyncio.Lock()

    async def allow(self) -> bool:
        async with self.lock:
            now = time.monotonic()
            dt = max(0.0, now - self.ts)
            self.tokens = min(self.burst, self.tokens + dt * self.rate)
            self.ts = now
            if self.tokens >= 1:
                self.tokens -= 1
                return True
            return False


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings: Settings | None = None) -> None:
        super().__init__(app)
        self.settings = settings or get_settings()
        self.metrics = get_metrics()
        self.rate = self.settings.rate_limit_rpm / 60.0
        self.burst = self.settings.rate_limit_burst
        self._buckets: dict[str, TokenBucket] = {}
        self._redis = None
        if self.settings.rate_limit_backend == "redis":
            import redis.asyncio as ar
            self._redis = ar.from_url(self.settings.redis_url, decode_responses=True)
        self._script = None

    async def dispatch(self, request: Request, call_next):
        tenant = getattr(request.state, "tenant", "anonymous")
        allowed = await self._check(tenant)
        if not allowed:
            self.metrics.rate_limited(tenant)
            retry_after = int(1 / self.rate) + 1 if self.rate > 0 else 60
            return JSONResponse(
                {"error": {"message": "请求过于频繁，请稍后重试", "type": "rate_limit"}},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)

    async def _check(self, tenant: str) -> bool:
        if self._redis:
            if self._script is None:
                self._script = self._redis.register_script(LUA_TOKEN_BUCKET)
            key = f"gw:rl:{tenant}"
            return bool(await self._script(
                keys=[key],
                args=[self.rate, self.burst, int(time.time())],
            ))
        if tenant not in self._buckets:
            self._buckets[tenant] = TokenBucket(self.rate, self.burst)
        return await self._buckets[tenant].allow()

    async def aclose(self) -> None:
        if self._redis:
            await self._redis.aclose()

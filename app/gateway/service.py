"""编排层：把路由、熔断、重试、缓存、计费、可观测串成一条完整链路。"""
from __future__ import annotations

import time
import uuid
from functools import lru_cache

from fastapi import Request

from ..billing import get_meter, get_quota_guard
from ..cache import get_exact_cache, get_semantic_cache, make_cache_key
from ..config import Settings, get_settings
from ..observability import get_logger, get_metrics, request_id_var
from ..schemas.request import ChatRequest, EmbeddingRequest
from ..schemas.response import (
    ChatChunk,
    ChatResponse,
    Choice,
    EmbeddingData,
    EmbeddingResponse,
    GatewayMeta,
    MessageOut,
    Usage,
)
from .adapter import build_registry
from .adapter.base import CompletionResult, ModelSpec, StreamChunk
from .circuit_breaker import CircuitBreaker
from .retry import retry_with_backoff
from .router import ModelRouter
from .stream import sse_stream as make_sse_stream

logger = get_logger()


class GatewayService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.metrics = get_metrics()
        self.meter = get_meter()
        self.quota = get_quota_guard()
        self.breaker = CircuitBreaker(settings, metrics=self.metrics)
        self.router = ModelRouter(settings, breaker=self.breaker)
        self.registry = build_registry(settings)
        self.exact_cache = get_exact_cache()
        self.semantic_cache = get_semantic_cache(
            self.registry.get("mock") if settings.mock_upstream else self.registry.get("openai")
        )
        self._rid = 0

    def _new_id(self) -> str:
        self._rid += 1
        return f"chatcmpl-{uuid.uuid4().hex[:12]}"

    async def chat(self, request: ChatRequest, http_request: Request, tenant: str):
        start = time.perf_counter()
        rid = request_id_var.get("-") or self._new_id()
        trace = getattr(http_request.state, "trace", None)

        # 1) 配额检查
        self.quota.check(tenant, self._tenant_spend(tenant))

        # 2) 精确缓存
        cache_key = make_cache_key(request, tenant)
        if request.temperature < 0.01:
            hit = await self.exact_cache.get(cache_key)
            if hit:
                self.metrics.cache("exact", True)
                # 缓存命中记一条零 token 记录，便于 stats 统计命中率
                await self.meter.record(
                    tenant, hit["model"], 0, 0, cache_hit=True,
                )
                hit["gateway"]["cache"] = "exact"
                hit["gateway"]["latency_ms"] = int((time.perf_counter() - start) * 1000)
                return ChatResponse(**hit)
            self.metrics.cache("exact", False)

        # 3) 语义缓存
        sem_hit, _ = await self.semantic_cache.get(request)
        if sem_hit:
            self.metrics.cache("semantic", True)
            await self.meter.record(
                tenant, sem_hit["model"], 0, 0, cache_hit=True,
            )
            sem_hit["gateway"]["latency_ms"] = int((time.perf_counter() - start) * 1000)
            sem_hit["gateway"]["cache"] = "semantic"
            return ChatResponse(**sem_hit)
        if self.settings.semantic_cache_enabled:
            self.metrics.cache("semantic", False)

        # 4) 选模型
        model, strategy = self.router.select(request)
        adapter = self.registry.get(model.provider)

        # 5) 调用（流式 / 非流式）
        if request.stream:
            return await self._stream(request, http_request, model, adapter, strategy, rid, start, tenant)

        result = await self._call_with_fallback(request, model, adapter, tenant)
        used_model = result["model"]
        completion = result["result"]

        # 6) 计费
        await self.meter.record(
            tenant, used_model.name,
            completion.prompt_tokens, completion.completion_tokens,
        )

        # 7) 组装响应
        meta = GatewayMeta(
            resolved_model=used_model.name,
            provider=used_model.provider,
            strategy=strategy,
            cache="miss",
            cost_usd=self.meter.calculate(
                used_model.name, completion.prompt_tokens, completion.completion_tokens
            ),
            latency_ms=int((time.perf_counter() - start) * 1000),
            request_id=rid,
            fallback_used=result["fallback_used"],
        )
        resp = ChatResponse(
            id=self._new_id(),
            model=used_model.name,
            choices=[Choice(message=MessageOut(
                content=completion.content, tool_calls=completion.tool_calls
            ), finish_reason=completion.finish_reason)],
            usage=Usage(
                prompt_tokens=completion.prompt_tokens,
                completion_tokens=completion.completion_tokens,
                total_tokens=completion.prompt_tokens + completion.completion_tokens,
            ),
            gateway=meta,
        )

        # 8) 回填缓存
        data = resp.model_dump()
        if request.temperature < 0.01:
            await self.exact_cache.set(cache_key, data)
        await self.semantic_cache.put(request, data)

        if trace:
            trace.finish("chat_total")
        return resp

    async def _call_with_fallback(self, request: ChatRequest, model: ModelSpec, adapter, tenant: str) -> dict:
        attempts = [(model, adapter)] + [
            (m, self.registry.get(m.provider))
            for m in (self.router.fallbacks_for(model) if request.gateway.allow_fallback else [])
        ]
        last_exc = None
        for idx, (m, ad) in enumerate(attempts):
            if not await self.breaker.allow(m.name):
                last_exc = RuntimeError(f"{m.name} 熔断中")
                continue
            trace = None
            try:
                async def call():
                    return await ad.complete(m.name, request)
                result: CompletionResult = await retry_with_backoff(
                    call, retries=1, base_delay=0.1,
                )
                self.breaker.record_success(m.name)
                self.metrics.upstream(m.name, m.provider, "fallback" if idx > 0 else "success")
                return {
                    "model": m, "result": result, "fallback_used": idx > 0,
                }
            except Exception as e:
                last_exc = e
                self.breaker.record_failure(m.name)
                self.metrics.upstream(m.name, m.provider, "failure")
                logger.warning("upstream_call_failed", model=m.name, error=str(e))
        raise last_exc or RuntimeError("所有上游调用失败")

    async def _stream(self, request, http_request, model, adapter, strategy, rid, start, tenant):
        if not await self.breaker.allow(model.name):
            fallbacks = self.router.fallbacks_for(model)
            if not fallbacks:
                raise RuntimeError(f"{model.name} 熔断且无可用降级模型")
            model = fallbacks[0]
            adapter = self.registry.get(model.provider)
        trace = getattr(http_request.state, "trace", None)
        if trace:
            trace.start("upstream_stream")

        ttft_started = [None]

        def on_first_token(ts):
            ttft_started[0] = ts
            self.metrics.observe_ttft(model.name, ts - start)

        def on_done(text, prompt, completion):
            self.breaker.record_success(model.name)
            self.metrics.upstream(model.name, model.provider, "success")
            import asyncio
            asyncio.create_task(self.meter.record(tenant, model.name, prompt, completion))
            if trace:
                trace.finish("upstream_stream")

        chunks = adapter.stream(model.name, request)
        response = make_sse_stream(
            chunks, http_request, rid, model.name,
            on_first_token=on_first_token, on_done=on_done,
        )
        return response

    async def embed(self, request: EmbeddingRequest, tenant: str) -> EmbeddingResponse:
        texts = [request.input] if isinstance(request.input, str) else request.input
        model = self.router.get(request.model) or self.router.models[0]
        adapter = self.registry.get(model.provider)
        vectors = await adapter.embed(model.name, texts)
        return EmbeddingResponse(
            model=model.name,
            data=[EmbeddingData(index=i, embedding=v) for i, v in enumerate(vectors)],
            usage=Usage(prompt_tokens=sum(len(t) // 2 for t in texts), total_tokens=0),
        )

    def _tenant_spend(self, tenant: str) -> float:
        summary = self.meter.summary()
        return summary["by_tenant"].get(tenant, 0.0)

    async def aclose(self) -> None:
        await self.registry.aclose()
        await self.exact_cache.aclose()

    # 监控/调试端点用
    def stats(self) -> dict:
        return {
            "billing": self.meter.summary(),
            "models": [m.name for m in self.router.models],
        }


@lru_cache
def get_gateway_service() -> GatewayService:
    return GatewayService(get_settings())

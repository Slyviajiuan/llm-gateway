"""Prometheus 指标：四黄金信号 + 业务指标（成本、缓存命中率）。"""
from __future__ import annotations

from functools import lru_cache

from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter(
    "gw_requests_total", "总请求数", ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "gw_request_latency_seconds",
    "端到端延迟",
    ["endpoint"],
    buckets=(0.05, 0.1, 0.2, 0.4, 0.6, 1.0, 1.5, 2.5, 5.0, 10.0),
)
TTFT = Histogram(
    "gw_ttft_seconds",
    "首 token 延迟",
    ["model"],
    buckets=(0.05, 0.1, 0.2, 0.4, 0.6, 1.0, 2.0, 5.0),
)
UPSTREAM_CALLS = Counter(
    "gw_upstream_calls_total", "上游调用数", ["model", "provider", "result"]
)
CACHE = Counter(
    "gw_cache_total", "缓存查询", ["level", "result"]
)
TOKENS = Counter(
    "gw_tokens_total", "token 消耗", ["model", "kind"]
)
COST = Counter(
    "gw_cost_usd_total", "累计成本(美元)", ["model"]
)
ACTIVE = Gauge("gw_inflight_requests", "在途请求数")
CIRCUIT_STATE = Gauge("gw_circuit_state", "熔断状态 0闭合 1半开 2断开", ["model"])
RATE_LIMIT_REJECTED = Counter("gw_rate_limit_rejected_total", "限流拒绝数", ["tenant"])


class Metrics:
    """封装指标操作，业务代码不直接依赖 prometheus_client。"""

    def observe_request(self, endpoint: str, status: int, latency_s: float, method: str = "POST") -> None:
        REQUESTS.labels(method=method, endpoint=endpoint, status=str(status)).inc()
        REQUEST_LATENCY.labels(endpoint=endpoint).observe(latency_s)

    def observe_ttft(self, model: str, seconds: float) -> None:
        TTFT.labels(model=model).observe(seconds)

    def upstream(self, model: str, provider: str, result: str) -> None:
        # result: success / failure / fallback
        UPSTREAM_CALLS.labels(model=model, provider=provider, result=result).inc()

    def cache(self, level: str, hit: bool) -> None:
        CACHE.labels(level=level, result="hit" if hit else "miss").inc()

    def tokens(self, model: str, prompt: int, completion: int) -> None:
        TOKENS.labels(model=model, kind="prompt").inc(prompt)
        TOKENS.labels(model=model, kind="completion").inc(completion)

    def cost(self, model: str, usd: float) -> None:
        COST.labels(model=model).inc(usd)

    def circuit(self, model: str, state_code: int) -> None:
        CIRCUIT_STATE.labels(model=model).set(state_code)

    def rate_limited(self, tenant: str) -> None:
        RATE_LIMIT_REJECTED.labels(tenant=tenant).inc()

    def inflight_inc(self) -> None:
        ACTIVE.inc()

    def inflight_dec(self) -> None:
        ACTIVE.dec()


@lru_cache
def get_metrics() -> Metrics:
    return Metrics()

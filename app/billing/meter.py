"""计量：记录每次请求的 token 与成本，内存后端可换成 Postgres。"""
from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache

from ..config import Settings, get_settings
from ..observability.metrics import get_metrics
from .price_table import get_price_table


@dataclass
class BillRecord:
    request_id: str
    tenant: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    cache_hit: bool
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class Meter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.prices = get_price_table()
        self.metrics = get_metrics()
        self._records: list[BillRecord] = []
        self._tenant_spend: dict[str, float] = defaultdict(float)
        self._lock = asyncio.Lock()

    def calculate(self, model: str, prompt: int, completion: int, cache_hit: bool = False) -> float:
        return self.prices.cost(model, prompt, completion, cache_hit)

    async def record(self, tenant: str, model: str, prompt: int, completion: int, cache_hit: bool = False) -> BillRecord:
        cost = self.calculate(model, prompt, completion, cache_hit)
        rec = BillRecord(
            request_id=f"bill_{uuid.uuid4().hex[:10]}",
            tenant=tenant,
            model=model,
            prompt_tokens=prompt,
            completion_tokens=completion,
            cost_usd=cost,
            cache_hit=cache_hit,
        )
        async with self._lock:
            self._records.append(rec)
            self._tenant_spend[tenant] += cost
        self.metrics.tokens(model, prompt, completion)
        self.metrics.cost(model, cost)
        return rec

    def summary(self) -> dict:
        total = sum(r.cost_usd for r in self._records)
        return {
            "requests": len(self._records),
            "total_cost_usd": round(total, 6),
            "cache_hits": sum(1 for r in self._records if r.cache_hit),
            "by_tenant": {k: round(v, 6) for k, v in self._tenant_spend.items()},
        }


@lru_cache
def get_meter() -> Meter:
    return Meter(get_settings())

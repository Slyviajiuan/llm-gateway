"""后台任务：定期聚合指标与账单，生产可换成独立 worker 进程。"""
from __future__ import annotations

import asyncio

from ..billing import get_meter
from ..observability import log_event


async def start_aggregator(interval_seconds: int = 60):
    meter = get_meter()
    while True:
        await asyncio.sleep(interval_seconds)
        log_event("billing_snapshot", **meter.summary())

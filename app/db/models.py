"""数据库模型：请求日志表（生产环境可替换为 SQLAlchemy/Postgres）。"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass
class RequestLog:
    request_id: str
    tenant: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: int
    cache: str
    status: int
    ts: str = ""

    def __post_init__(self):
        if not self.ts:
            self.ts = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class MemoryLogStore:
    def __init__(self) -> None:
        self._logs: list[RequestLog] = []

    async def add(self, log: RequestLog) -> None:
        self._logs.append(log)

    def all(self) -> list[RequestLog]:
        return list(self._logs)


_log_store = MemoryLogStore()


def init_db() -> MemoryLogStore:
    return _log_store

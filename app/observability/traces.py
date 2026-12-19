"""轻量 trace：用 ContextVar 贯穿一次请求，记录关键 span 耗时。"""
from __future__ import annotations

import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def new_request_id() -> str:
    rid = f"req_{uuid.uuid4().hex[:12]}"
    request_id_var.set(rid)
    return rid


@dataclass
class Span:
    name: str
    start: float = field(default_factory=time.perf_counter)
    end: float | None = None

    @property
    def ms(self) -> int:
        end = self.end if self.end is not None else time.perf_counter()
        return int((end - self.start) * 1000)


class Trace:
    """一次请求内的 span 集合，最终可整体打印/上报。"""

    def __init__(self, request_id: str) -> None:
        self.request_id = request_id
        self.spans: dict[str, int] = {}
        self._stack: dict[str, Span] = {}

    def start(self, name: str) -> None:
        self._stack[name] = Span(name)

    def finish(self, name: str) -> None:
        span = self._stack.pop(name, None)
        if span:
            span.end = time.perf_counter()
            self.spans[name] = span.ms

    def as_dict(self) -> dict:
        return {"request_id": self.request_id, "spans_ms": self.spans}

"""三态熔断器：闭合 → 断开 → 半开 → 闭合/断开，防雪崩。"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from ..config import Settings


class CircuitOpenError(Exception):
    def __init__(self, model: str) -> None:
        super().__init__(f"模型 {model} 熔断器处于断开状态")
        self.model = model


@dataclass
class BreakerState:
    failures: int = 0
    successes: int = 0
    opened_at: float = 0.0
    state: str = "closed"  # closed | open | half_open
    half_open_calls: int = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class CircuitBreaker:
    def __init__(self, settings: Settings, metrics=None) -> None:
        self.failure_threshold = settings.breaker_failure_threshold
        self.recovery_timeout = settings.breaker_recovery_timeout_seconds
        self.half_open_max = settings.breaker_half_open_max_calls
        self.metrics = metrics
        self._states: dict[str, BreakerState] = {}
        self._lock = asyncio.Lock()

    def _get(self, model: str) -> BreakerState:
        if model not in self._states:
            self._states[model] = BreakerState()
        return self._states[model]

    def is_open(self, model: str) -> bool:
        st = self._get(model)
        if st.state == "open":
            # 到达恢复时间 → 转为半开，放行探针流量
            if time.monotonic() - st.opened_at >= self.recovery_timeout:
                st.state = "half_open"
                st.half_open_calls = 0
                self._emit(model, 1)
                return False
            return True
        return False

    async def allow(self, model: str) -> bool:
        """调用前检查：返回是否允许调用。半开态限制探针数量。"""
        st = self._get(model)
        if self.is_open(model):
            return False
        if st.state == "half_open":
            async with self._lock:
                if st.half_open_calls >= self.half_open_max:
                    return False
                st.half_open_calls += 1
        return True

    def record_success(self, model: str) -> None:
        st = self._get(model)
        if st.state == "half_open":
            st.state = "closed"
            st.failures = 0
            st.half_open_calls = 0
            self._emit(model, 0)
        else:
            st.failures = 0

    def record_failure(self, model: str) -> None:
        st = self._get(model)
        if st.state == "half_open":
            st.state = "open"
            st.opened_at = time.monotonic()
            self._emit(model, 2)
            return
        st.failures += 1
        if st.failures >= self.failure_threshold:
            st.state = "open"
            st.opened_at = time.monotonic()
            self._emit(model, 2)

    def state_of(self, model: str) -> str:
        return self._get(model).state

    def _emit(self, model: str, code: int) -> None:
        if self.metrics:
            self.metrics.circuit(model, code)

"""熔断器状态机单测。"""
from __future__ import annotations

import asyncio

from app.config import Settings
from app.gateway.circuit_breaker import CircuitBreaker


def make_breaker(**kw) -> CircuitBreaker:
    base = dict(
        breaker_failure_threshold=2,
        breaker_recovery_timeout_seconds=1,
        breaker_half_open_max_calls=1,
    )
    base.update(kw)
    return CircuitBreaker(Settings(**base))


def test_opens_after_threshold():
    b = make_breaker()
    assert b.is_open("m") is False
    b.record_failure("m")
    b.record_failure("m")
    assert b.is_open("m") is True


def test_half_open_after_recovery():
    b = make_breaker(breaker_recovery_timeout_seconds=0)
    b.record_failure("m")
    b.record_failure("m")
    # timeout=0 表示立即到达恢复时间，首次 is_open 即触发半开
    assert b.is_open("m") is False
    assert b.state_of("m") == "half_open"


def test_success_closes_from_half_open():
    b = make_breaker(breaker_recovery_timeout_seconds=0)
    b.record_failure("m")
    b.record_failure("m")
    b.is_open("m")
    b.record_success("m")
    assert b.state_of("m") == "closed"

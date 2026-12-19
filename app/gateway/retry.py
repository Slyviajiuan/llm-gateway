"""重试：指数退避 + 抖动，避免重试风暴。"""
from __future__ import annotations

import asyncio
import random
from typing import Awaitable, Callable, TypeVar

T = TypeVar("T")


class RetryError(Exception):
    def __init__(self, message: str, attempts: int) -> None:
        super().__init__(message)
        self.attempts = attempts


async def retry_with_backoff(
    fn: Callable[[], Awaitable[T]],
    retries: int = 2,
    base_delay: float = 0.2,
    max_delay: float = 2.0,
    exceptions: tuple[type[Exception], ...] = (Exception,),
) -> T:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return await fn()
        except exceptions as e:
            last_exc = e
            if attempt == retries:
                break
            # 指数退避 + 全抖动
            delay = min(max_delay, base_delay * (2 ** attempt))
            delay = random.uniform(0, delay)
            await asyncio.sleep(delay)
    raise RetryError(f"重试 {retries} 次后仍失败: {last_exc}", attempts=retries + 1)

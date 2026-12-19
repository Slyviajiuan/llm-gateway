"""租户配额：超支保护，防止单个租户把成本烧爆。"""
from __future__ import annotations

from ..config import Settings, get_settings


class QuotaExceeded(Exception):
    pass


class QuotaGuard:
    DEFAULT_LIMIT_USD = 10.0

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._limits: dict[str, float] = {}

    def set_limit(self, tenant: str, usd: float) -> None:
        self._limits[tenant] = usd

    def check(self, tenant: str, current_spend: float) -> None:
        limit = self._limits.get(tenant, self.DEFAULT_LIMIT_USD)
        if current_spend >= limit:
            raise QuotaExceeded(
                f"租户 {tenant} 已用 ${current_spend:.4f}，达到上限 ${limit:.2f}"
            )


from functools import lru_cache


@lru_cache
def get_quota_guard() -> QuotaGuard:
    return QuotaGuard(get_settings())

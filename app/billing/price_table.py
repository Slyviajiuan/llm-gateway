"""单价表：从 configs/models.yaml 读取，区分输入/输出/缓存 token。"""
from __future__ import annotations

from functools import lru_cache

from ..config import Settings, get_settings, load_yaml


class PriceTable:
    def __init__(self, settings: Settings) -> None:
        cfg = load_yaml(settings.models_path)
        self._prices: dict[str, tuple[float, float]] = {}
        for m in cfg.get("models", []):
            self._prices[m["name"]] = (
                float(m.get("cost_input_per_mtok", 0.0)),
                float(m.get("cost_output_per_mtok", 0.0)),
            )
        # 缓存命中折扣
        self.cache_discount = float(cfg.get("cache_discount", 0.1))

    def cost(self, model: str, prompt_tokens: int, completion_tokens: int, cache_hit: bool = False) -> float:
        cin, cout = self._prices.get(model, (0.0, 0.0))
        cost = (prompt_tokens / 1_000_000) * cin + (completion_tokens / 1_000_000) * cout
        if cache_hit:
            cost *= self.cache_discount
        return round(cost, 8)


@lru_cache
def get_price_table() -> PriceTable:
    return PriceTable(get_settings())

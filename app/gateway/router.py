"""模型路由：按成本/延迟/能力/权重选模型，避开熔断中的模型。"""
from __future__ import annotations

import random
from typing import Literal

from ..config import Settings, load_yaml
from ..schemas.request import ChatRequest
from .adapter.base import ModelSpec


class ModelRouter:
    def __init__(self, settings: Settings, breaker=None) -> None:
        self.settings = settings
        self.breaker = breaker
        cfg = load_yaml(settings.models_path)
        self.models: list[ModelSpec] = [
            ModelSpec.from_dict(m) for m in cfg.get("models", [])
        ]
        if not self.models:
            raise ValueError(f"模型清单为空: {settings.models_path}")
        self._by_name = {m.name: m for m in self.models}
        routing = load_yaml(settings.routing_path)
        self.strategy: str = routing.get("strategy", "balanced")
        self.fallbacks: list[str] = routing.get("fallback_models", [])

    def get(self, name: str) -> ModelSpec | None:
        return self._by_name.get(name)

    def select(
        self,
        request: ChatRequest,
        strategy: Literal["cost", "latency", "balanced"] | None = None,
    ) -> tuple[ModelSpec, str]:
        """返回 (选中模型, 实际使用的策略)。"""
        strat = strategy or request.gateway.strategy or self.strategy

        candidates = self.models
        # 能力过滤：如需要 tools 则必须有 function_call 能力
        if request.tools:
            candidates = [m for m in candidates if "function_call" in m.capabilities]
        # 上下文窗口过滤
        approx_tokens = sum(len(str(m.content)) // 2 for m in request.messages)
        candidates = [m for m in candidates if m.context_window >= approx_tokens]
        # 熔断过滤
        if self.breaker:
            candidates = [m for m in candidates if not self.breaker.is_open(m.name)]
        if not candidates:
            candidates = [m for m in self.models if not (self.breaker and self.breaker.is_open(m.name))]
        if not candidates:
            raise RuntimeError("所有模型均处于熔断状态，无可用模型")

        # 用户显式偏好
        if request.gateway.prefer and request.gateway.prefer in self._by_name:
            preferred = self._by_name[request.gateway.prefer]
            if preferred in candidates:
                return preferred, "prefer"

        if strat == "cost":
            chosen = min(candidates, key=lambda m: m.cost_input_per_mtok + m.cost_output_per_mtok)
        elif strat == "latency":
            chosen = min(candidates, key=lambda m: m.avg_latency_ms)
        elif strat == "balanced":
            chosen = min(candidates, key=lambda m: self._balance_score(m))
        else:
            chosen = random.choices(candidates, weights=[m.weight for m in candidates], k=1)[0]
        return chosen, strat

    def _balance_score(self, m: ModelSpec) -> float:
        """归一化后的成本 + 延迟加权，越小越优。"""
        cost = m.cost_input_per_mtok + m.cost_output_per_mtok
        # 成本按 20 美元/百万token 归一，延迟按 2000ms 归一
        return 0.6 * (cost / 20.0) + 0.4 * (m.avg_latency_ms / 2000.0)

    def fallbacks_for(self, failed: ModelSpec) -> list[ModelSpec]:
        result = []
        for name in self.fallbacks:
            m = self._by_name.get(name)
            if m and m.name != failed.name and not (self.breaker and self.breaker.is_open(m.name)):
                result.append(m)
        return result

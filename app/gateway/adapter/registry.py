"""适配器注册表：按 provider 选择实现，统一入口。"""
from __future__ import annotations

from .base import BaseAdapter
from .mock import MockAdapter
from .openai import OpenAIAdapter
from .anthropic import AnthropicAdapter
from .vllm import VLLMAdapter

from ...config import Settings, load_yaml


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, BaseAdapter] = {}

    def register(self, provider: str, adapter: BaseAdapter) -> None:
        self._adapters[provider] = adapter

    def get(self, provider: str) -> BaseAdapter:
        if provider not in self._adapters:
            raise KeyError(f"未注册的 provider: {provider}")
        return self._adapters[provider]

    async def aclose(self) -> None:
        for a in self._adapters.values():
            close = getattr(a, "aclose", None)
            if close:
                await close()


def build_registry(settings: Settings) -> AdapterRegistry:
    reg = AdapterRegistry()
    if settings.mock_upstream:
        reg.register("mock", MockAdapter(latency_ms=settings.mock_latency_ms))
        reg.register("openai", MockAdapter(latency_ms=settings.mock_latency_ms))
        reg.register("anthropic", MockAdapter(latency_ms=settings.mock_latency_ms))
        reg.register("vllm", MockAdapter(latency_ms=settings.mock_latency_ms))
    else:
        if settings.openai_api_key:
            reg.register("openai", OpenAIAdapter(api_key=settings.openai_api_key))
        if settings.anthropic_api_key:
            reg.register("anthropic", AnthropicAdapter(api_key=settings.anthropic_api_key))
        reg.register("vllm", VLLMAdapter(base_url=settings.vllm_base_url))
    return reg

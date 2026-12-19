"""vLLM 适配器：本地自部署模型，走 OpenAI 兼容协议。"""
from __future__ import annotations

from .openai import OpenAIAdapter


class VLLMAdapter(OpenAIAdapter):
    provider = "vllm"

    def __init__(self, base_url: str, api_key: str = "EMPTY", **kwargs) -> None:
        super().__init__(api_key=api_key, base_url=base_url, **kwargs)

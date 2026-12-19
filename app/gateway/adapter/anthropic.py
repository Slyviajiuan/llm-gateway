"""Anthropic 适配器：展示不同厂商 system 消息 / usage 字段如何被归一化。"""
from __future__ import annotations

from typing import AsyncIterator

import httpx

from ...schemas.request import ChatRequest
from .base import BaseAdapter, CompletionResult, StreamChunk


class AnthropicAdapter(BaseAdapter):
    provider = "anthropic"

    def __init__(self, api_key: str, base_url: str = "https://api.anthropic.com/v1", **kwargs) -> None:
        super().__init__(**kwargs)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                },
                timeout=httpx.Timeout(60.0, connect=5.0),
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
            )
        return self._client

    def _payload(self, model: str, request: ChatRequest) -> dict:
        # Anthropic 要求 system 单独成字段，且不能有 role=system 的消息
        system = "\n".join(
            m.content for m in request.messages
            if m.role == "system" and isinstance(m.content, str)
        )
        messages = [
            {"role": m.role, "content": m.content}
            for m in request.messages if m.role != "system"
        ]
        body = {
            "model": model,
            "messages": messages,
            "max_tokens": request.max_tokens or 1024,
            "temperature": request.temperature,
        }
        if system:
            body["system"] = system
        return body

    async def complete(self, model: str, request: ChatRequest) -> CompletionResult:
        resp = await self.client.post("/messages", json=self._payload(model, request))
        resp.raise_for_status()
        data = resp.json()
        text = "".join(b.get("text", "") for b in data.get("content", []))
        usage = data.get("usage", {})
        return CompletionResult(
            content=text,
            prompt_tokens=usage.get("input_tokens", 0),
            completion_tokens=usage.get("output_tokens", 0),
            finish_reason=data.get("stop_reason", "stop"),
            raw=data,
        )

    async def stream(self, model: str, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        payload = self._payload(model, request)
        payload["stream"] = True
        async with self.client.stream("POST", "/messages", json=payload) as resp:
            resp.raise_for_status()
            import json
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()
                if data_str == "[DONE]":
                    break
                evt = json.loads(data_str)
                t = evt.get("type")
                if t == "content_block_delta":
                    text = evt.get("delta", {}).get("text", "")
                    if text:
                        yield StreamChunk(delta=text)
                elif t == "message_delta":
                    usage = evt.get("usage", {})
                    if usage.get("output_tokens"):
                        yield StreamChunk(delta="", finish_reason=evt.get("delta", {}).get("stop_reason"), usage=(0, usage["output_tokens"]))
                elif t == "message_start":
                    usage = evt.get("message", {}).get("usage", {})
                    if usage.get("input_tokens"):
                        yield StreamChunk(delta="", usage=(usage["input_tokens"], 0))

    async def aclose(self) -> None:
        if self._client:
            await self._client.aclose()

"""OpenAI 适配器：真实上游，展示协议差异如何被抽象层抹平。"""
from __future__ import annotations

from typing import AsyncIterator

import httpx

from ...schemas.request import ChatRequest
from .base import BaseAdapter, CompletionResult, StreamChunk


class OpenAIAdapter(BaseAdapter):
    provider = "openai"

    def __init__(self, api_key: str, base_url: str = "https://api.openai.com/v1", **kwargs) -> None:
        super().__init__(**kwargs)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=httpx.Timeout(60.0, connect=5.0),
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
            )
        return self._client

    def _payload(self, model: str, request: ChatRequest) -> dict:
        body = {
            "model": model,
            "messages": request.cache_messages(),
            "temperature": request.temperature,
        }
        if request.max_tokens:
            body["max_tokens"] = request.max_tokens
        if request.response_format:
            body["response_format"] = request.response_format
        if request.tools:
            body["tools"] = request.tools
        return body

    async def complete(self, model: str, request: ChatRequest) -> CompletionResult:
        resp = await self.client.post("/chat/completions", json=self._payload(model, request))
        resp.raise_for_status()
        data = resp.json()
        choice = data["choices"][0]
        usage = data.get("usage", {})
        return CompletionResult(
            content=choice["message"].get("content") or "",
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            finish_reason=choice.get("finish_reason", "stop"),
            tool_calls=choice["message"].get("tool_calls"),
            raw=data,
        )

    async def stream(self, model: str, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        payload = self._payload(model, request)
        payload["stream"] = True
        payload["stream_options"] = {"include_usage": True}
        async with self.client.stream("POST", "/chat/completions", json=payload) as resp:
            resp.raise_for_status()
            buffer = ""
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()
                if data_str == "[DONE]":
                    break
                import json
                chunk = json.loads(data_str)
                if chunk.get("usage"):
                    u = chunk["usage"]
                    yield StreamChunk(
                        delta="", finish_reason=None,
                        usage=(u.get("prompt_tokens", 0), u.get("completion_tokens", 0)),
                    )
                    continue
                delta = chunk["choices"][0].get("delta", {})
                content = delta.get("content")
                if content:
                    yield StreamChunk(delta=content)
                if chunk["choices"][0].get("finish_reason"):
                    yield StreamChunk(delta="", finish_reason=chunk["choices"][0]["finish_reason"])

    async def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        resp = await self.client.post("/embeddings", json={"model": model, "input": texts})
        resp.raise_for_status()
        return [d["embedding"] for d in resp.json()["data"]]

    async def aclose(self) -> None:
        if self._client:
            await self._client.aclose()

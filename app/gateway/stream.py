"""SSE 流式封装：逐 chunk 转发，记录 TTFT，检测客户端断连。"""
from __future__ import annotations

import json
import time
from typing import AsyncIterator

from fastapi import Request
from starlette.responses import StreamingResponse

from ..schemas.request import ChatRequest
from .adapter.base import StreamChunk


def sse_stream(
    chunks: AsyncIterator[StreamChunk],
    request: Request,
    request_id: str,
    model: str,
    on_first_token=None,
    on_done=None,
) -> StreamingResponse:
    async def gen() -> AsyncIterator[bytes]:
        first = True
        accumulated = ""
        prompt_tokens = 0
        completion_tokens = 0
        try:
            async for chunk in chunks:
                # 客户端断连 → 停止上游调用，省钱
                if await request.is_disconnected():
                    break
                if chunk.delta and first:
                    first = False
                    if on_first_token:
                        on_first_token(time.perf_counter())
                accumulated += chunk.delta
                if chunk.usage:
                    prompt_tokens, completion_tokens = chunk.usage
                payload = {
                    "id": request_id,
                    "object": "chat.completion.chunk",
                    "model": model,
                    "choices": [{
                        "index": 0,
                        "delta": {"role": "assistant", "content": chunk.delta},
                        "finish_reason": chunk.finish_reason,
                    }],
                }
                yield b"data: " + json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n\n"
            # 结尾 chunk：带 usage 与网关元信息
            final = {
                "id": request_id,
                "object": "chat.completion.chunk",
                "model": model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
                "gateway": {"request_id": request_id, "cache": "miss"},
            }
            yield b"data: " + json.dumps(final, ensure_ascii=False).encode("utf-8") + b"\n\n"
            yield b"data: [DONE]\n\n"
        finally:
            if on_done:
                on_done(accumulated, prompt_tokens, completion_tokens)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Request-Id": request_id},
    )

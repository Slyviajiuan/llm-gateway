"""缓存键设计：规范化请求 + tenant/user 隔离，防串号。"""
from __future__ import annotations

import hashlib

import orjson

from ..schemas.request import ChatRequest


def make_cache_key(request: ChatRequest, tenant: str) -> str:
    """只把影响答案的字段纳入 key；temperature>0 时不做精确缓存。"""
    payload = {
        "messages": request.cache_messages(),
        "temperature": 0 if request.temperature < 0.01 else None,
        "max_tokens": request.max_tokens,
        "tools": request.tools,
        "response_format": request.response_format,
        "tenant": tenant,
        "user": request.user,
    }
    raw = orjson.dumps(payload, option=orjson.OPT_SORT_KEYS)
    return "gw:exact:" + hashlib.sha256(raw).hexdigest()

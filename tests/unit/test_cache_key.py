"""缓存键隔离性单测。"""
from __future__ import annotations

from app.cache.key import make_cache_key
from app.schemas.request import ChatRequest, GatewayModel, Message


def test_same_request_same_key():
    a = ChatRequest(messages=[Message(role="user", content="hi")], temperature=0)
    b = ChatRequest(messages=[Message(role="user", content="hi")], temperature=0)
    assert make_cache_key(a, "t1") == make_cache_key(b, "t1")


def test_tenant_isolation():
    a = ChatRequest(messages=[Message(role="user", content="hi")], temperature=0)
    assert make_cache_key(a, "t1") != make_cache_key(a, "t2")


def test_temperature_disables_cache():
    a = ChatRequest(messages=[Message(role="user", content="hi")], temperature=0)
    b = ChatRequest(messages=[Message(role="user", content="hi")], temperature=0.8)
    assert make_cache_key(a, "t1") != make_cache_key(b, "t1")

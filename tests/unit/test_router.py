"""路由策略单测。"""
from __future__ import annotations

from app.config import get_settings
from app.gateway.router import ModelRouter
from app.schemas.request import ChatRequest, Message


def make_request(**kw) -> ChatRequest:
    return ChatRequest(messages=[Message(role="user", content="你好")], **kw)


def test_cost_strategy_selects_cheapest():
    r = ModelRouter(get_settings())
    model, strat = r.select(make_request(), strategy="cost")
    assert strat == "cost"
    assert model.name in ("gpt-4o-mini", "Qwen2.5-7B-Instruct")


def test_latency_strategy_selects_fastest():
    r = ModelRouter(get_settings())
    model, _ = r.select(make_request(), strategy="latency")
    assert model.name == "Qwen2.5-7B-Instruct"


def test_tools_filter():
    r = ModelRouter(get_settings())
    req = make_request(tools=[{"type": "function", "function": {}}])
    model, _ = r.select(req, strategy="cost")
    assert "function_call" in model.capabilities

"""测试夹具：强制 mock 模式，避免任何真实网络调用。"""
from __future__ import annotations

import os

os.environ["GW_MOCK_UPSTREAM"] = "true"
os.environ["GW_CACHE_BACKEND"] = "memory"
os.environ["GW_RATE_LIMIT_BACKEND"] = "memory"
os.environ["GW_MOCK_LATENCY_MS"] = "0"

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer sk-test-123"}

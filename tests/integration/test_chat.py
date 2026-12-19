"""端到端集成测试：全链路 mock，不烧真钱。"""
from __future__ import annotations


def test_health(client):
    r = client.get("/v1/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ready(client):
    r = client.get("/v1/readyz")
    assert r.status_code == 200
    assert len(r.json()["models"]) >= 1


def test_auth_required(client):
    r = client.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 401


def test_chat_completion(client, auth_headers):
    r = client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": "你好，测试一下"}],
            "temperature": 0,
        },
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["choices"][0]["message"]["content"]
    assert data["gateway"]["resolved_model"]
    assert data["gateway"]["request_id"]


def test_exact_cache_hit(client, auth_headers):
    payload = {
        "model": "auto",
        "messages": [{"role": "user", "content": "缓存测试唯一问题"}],
        "temperature": 0,
    }
    r1 = client.post("/v1/chat/completions", json=payload, headers=auth_headers)
    r2 = client.post("/v1/chat/completions", json=payload, headers=auth_headers)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r2.json()["gateway"]["cache"] == "exact"
    # 缓存命中延迟应显著更低
    assert r2.json()["gateway"]["latency_ms"] <= r1.json()["gateway"]["latency_ms"]


def test_validation_error(client, auth_headers):
    r = client.post("/v1/chat/completions", json={"messages": []}, headers=auth_headers)
    assert r.status_code in (400, 422)


def test_metrics_endpoint(client):
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "gw_requests_total" in r.text

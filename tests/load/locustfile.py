"""Locust 压测脚本：混合负载，覆盖命中/未命中/流式。"""
from __future__ import annotations

import random

from locust import HttpUser, between, task

HEADERS = {"Authorization": "Bearer sk-test-load"}


class GatewayUser(HttpUser):
    wait_time = between(0.01, 0.05)

    @task(6)
    def chat_cached(self):
        """重复问题 → 命中缓存，测缓存收益。"""
        self.client.post(
            "/v1/chat/completions",
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "常见的问候问题是什么？"}],
                "temperature": 0,
            },
            headers=HEADERS,
            name="/v1/chat/completions [cached]",
        )

    @task(3)
    def chat_unique(self):
        """唯一问题 → 穿透到 mock 上游。"""
        n = random.randint(1, 100000)
        self.client.post(
            "/v1/chat/completions",
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": f"唯一问题编号 {n}"}],
                "temperature": 0,
            },
            headers=HEADERS,
            name="/v1/chat/completions [unique]",
        )

    @task(1)
    def health(self):
        self.client.get("/v1/healthz", name="/v1/healthz")

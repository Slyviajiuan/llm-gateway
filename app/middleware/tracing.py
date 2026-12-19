"""Trace 中间件：注入 request_id，记录端到端延迟与在途数。"""
from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from ..observability import get_metrics, log_event, new_request_id, request_id_var
from ..observability.traces import Trace


class TracingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        token = request_id_var.set(new_request_id())
        metrics = get_metrics()
        trace = Trace(request_id_var.get())
        request.state.trace = trace
        metrics.inflight_inc()
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            latency = time.perf_counter() - start
            metrics.observe_request(request.url.path, status, latency, method=request.method)
            metrics.inflight_dec()
            log_event(
                "request_done",
                path=request.url.path,
                status=status,
                latency_ms=int(latency * 1000),
                spans=trace.as_dict()["spans_ms"],
            )
            request_id_var.reset(token)

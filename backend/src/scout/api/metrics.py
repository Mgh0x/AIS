"""Request metrics middleware for scout-api (FAZ 010).

Low-cardinality attributes only (method, route pattern, status class) — never
per-request identifiers (cardinality guidance from R2026-007). Metrics flow via
OTLP to the collector, which re-exports Prometheus format on :8889.
"""

from __future__ import annotations

import time

from fastapi import Request
from fastapi.routing import APIRoute
from opentelemetry import metrics
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

_REQUESTS = "scout.http.requests"
_DURATION = "scout.http.request.duration"


class RequestMetricsMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: object) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        meter = metrics.get_meter("scout", version="0.1.0")
        self._counter = meter.create_counter(_REQUESTS, unit="1", description="HTTP requests")
        self._histogram = meter.create_histogram(
            _DURATION,
            unit="s",
            description="HTTP request duration",
        )

    async def dispatch(self, request: Request, call_next: object) -> Response:
        start = time.perf_counter()
        route = request.scope.get("route")
        path = route.path if isinstance(route, APIRoute) else "unmatched"
        try:
            response: Response = await call_next(request)  # type: ignore[operator]
        except Exception:
            labels = {
                "method": request.method,
                "route": path,
                "status_class": "5xx",
            }
            self._counter.add(1, labels)
            self._histogram.record(time.perf_counter() - start, labels)
            raise
        labels = {
            "method": request.method,
            "route": path,
            "status_class": f"{response.status_code // 100}xx",
        }
        self._counter.add(1, labels)
        self._histogram.record(time.perf_counter() - start, labels)
        return response

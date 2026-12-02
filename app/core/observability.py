from time import perf_counter

import structlog
from prometheus_client import CollectorRegistry, Counter, Histogram


registry = CollectorRegistry()
request_count = Counter(
    "docmind_http_requests_total",
    "Completed HTTP requests by method, route template and status.",
    ("method", "route", "status"),
    registry=registry,
)
request_duration = Histogram(
    "docmind_http_request_duration_seconds",
    "Time to complete an HTTP request in seconds.",
    ("method", "route"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
    registry=registry,
)
HTTP_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
logger = structlog.get_logger("docmind.http")


class ObservabilityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") == "/metrics":
            await self.app(scope, receive, send)
            return

        started = perf_counter()
        status = 500

        async def capture_status(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            duration = perf_counter() - started
            method = scope.get("method")
            method = method if method in HTTP_METHODS else "OTHER"
            route = getattr(scope.get("route"), "path_format", None) or "unmatched"
            request_count.labels(method, route, status).inc()
            request_duration.labels(method, route).observe(duration)

            log = logger.error if status >= 500 else logger.info
            log(
                "request.completed",
                method=method,
                route=route,
                status_code=status,
                duration_ms=round(duration * 1000, 1),
            )

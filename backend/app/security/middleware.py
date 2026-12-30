from __future__ import annotations

import time
import uuid

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.observability.logging import correlation_id_ctx, get_logger, trace_id_ctx
from app.observability.metrics import metrics_registry

logger = get_logger("ekip.http")


class SecurityAndObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        tid = request.headers.get("X-Trace-ID") or uuid.uuid4().hex
        c_tok = correlation_id_ctx.set(cid)
        t_tok = trace_id_ctx.set(tid)

        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            metrics_registry.inc("http_requests")
            metrics_registry.observe_ms("http_request", elapsed_ms)

        response.headers["X-Correlation-ID"] = cid
        response.headers["X-Trace-ID"] = tid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["X-XSS-Protection"] = "1; mode=block"

        if not request.url.path.startswith("/docs") and not request.url.path.startswith("/redoc"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self'; frame-ancestors 'none'"
            )

        if response.status_code >= 500:
            metrics_registry.inc("http_errors_5xx")
        elif response.status_code >= 400:
            metrics_registry.inc("http_errors_4xx")

        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            latency_ms=round(elapsed_ms, 2),
        )
        correlation_id_ctx.reset(c_tok)
        trace_id_ctx.reset(t_tok)
        return response

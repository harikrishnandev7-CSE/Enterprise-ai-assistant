"""
middleware/security.py
----------------------
Phase 3 API Security, Request-ID Tracing, Security Headers, and Bounded Rate Limiting.

NOTE: BoundedRateLimitMiddleware is an in-memory single-instance limiter
(designed for 1 Uvicorn worker). It is not shared across multiple workers.
"""

import logging
import os
import threading
import time
import uuid
from collections import OrderedDict
from typing import List

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.models.errors import ErrorCode

logger = logging.getLogger("enterprise_ai.security")

DEFAULT_DEV_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
]


def get_cors_origins() -> List[str]:
    """
    Resolve explicit CORS origins from ALLOWED_ORIGINS.
    Never returns '*' so allow_credentials=True remains spec-compliant and safe.
    """
    raw = os.getenv("ALLOWED_ORIGINS", "")
    parsed = [o.strip() for o in raw.split(",") if o.strip() and o.strip() != "*"]
    if parsed:
        return parsed
    return list(DEFAULT_DEV_ORIGINS)


class SecurityHeadersAndRequestIDMiddleware(BaseHTTPMiddleware):
    """Attach X-Request-ID and standard security headers; log sanitized request metadata."""

    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        request.state.request_id = req_id
        t0 = time.perf_counter()

        response = await call_next(request)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        logger.info(
            "req_id=%s method=%s path=%s status=%d duration_ms=%.2f",
            req_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response


class BoundedRateLimitMiddleware(BaseHTTPMiddleware):
    """
    Bounded in-memory sliding-window rate limiter for a single application instance.
    Evicts stale/oldest IPs when tracked IP count exceeds max_tracked_ips.
    """

    def __init__(
        self,
        app,
        window_seconds: int = 60,
        max_requests: int = 60,
        auth_max_requests: int = 20,
        max_tracked_ips: int = 2000,
    ):
        super().__init__(app)
        self.window_seconds = window_seconds
        self.max_requests = max_requests
        self.auth_max_requests = auth_max_requests
        self.max_tracked_ips = max_tracked_ips
        self._history: OrderedDict[str, List[float]] = OrderedDict()
        self._lock = threading.Lock()

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        is_auth_route = path.startswith("/api/auth/login")
        is_protected_heavy = path.startswith((
            "/chat", "/api/chat", "/rag/search", "/api/rag/search", "/api/documents/upload"
        ))

        if is_auth_route or is_protected_heavy:
            client_ip = request.client.host if request.client else "127.0.0.1"
            bucket_key = f"{client_ip}:{'auth' if is_auth_route else 'api'}"
            limit = self.auth_max_requests if is_auth_route else self.max_requests
            now = time.time()

            with self._lock:
                timestamps = [t for t in self._history.get(bucket_key, []) if now - t < self.window_seconds]
                if len(timestamps) >= limit:
                    self._history[bucket_key] = timestamps
                    self._history.move_to_end(bucket_key)
                    return JSONResponse(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        content={
                            "success": False,
                            "error": {
                                "code": ErrorCode.RATE_LIMIT_EXCEEDED,
                                "message": "Too many requests. Please slow down and try again shortly.",
                            },
                            "detail": "Too many requests. Please slow down and try again shortly.",
                        },
                    )
                timestamps.append(now)
                self._history[bucket_key] = timestamps
                self._history.move_to_end(bucket_key)

                # Evict oldest entries if IP table exceeds max_tracked_ips
                while len(self._history) > self.max_tracked_ips:
                    self._history.popitem(last=False)

        return await call_next(request)

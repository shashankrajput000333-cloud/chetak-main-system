"""Middleware for Backend API (Pod 5).

Includes:
  - Request logging with timing
  - Rate limiting (simple token bucket)
  - Request ID injection
"""
from __future__ import annotations
import hmac
import logging
import time
import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response, JSONResponse

logger = logging.getLogger(__name__)

SENSITIVE_HEADERS = {"authorization", "cookie", "x-trading-pin"}


def _redact_headers(request: Request) -> dict[str, str]:
    redacted: dict[str, str] = {}
    for key, value in request.headers.items():
        redacted[key] = "[REDACTED]" if key.lower() in SENSITIVE_HEADERS else value
    return redacted


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())[:8]
        request.state.request_id = request_id
        start = time.monotonic()
        response = await call_next(request)
        elapsed = (time.monotonic() - start) * 1000
        safe_headers = _redact_headers(request)
        logger.info(
            "%s %s %d %.1fms [%s] headers=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed,
            request_id,
            safe_headers,
        )
        response.headers["X-Request-ID"] = request_id
        return response


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        csrf_enforce = bool(getattr(request.app.state, "csrf_enforce", True))
        csrf_cookie_name = str(getattr(request.app.state, "csrf_cookie_name", "csrf_token"))
        csrf_header_name = str(getattr(request.app.state, "csrf_header_name", "X-CSRF-Token"))
        exempt_paths = set(
            getattr(
                request.app.state,
                "csrf_exempt_paths",
                {
                    "/api/v1/auth/login",
                    "/api/v1/auth/register",
                    "/api/v1/auth/refresh",
                    "/api/v1/auth/csrf",
                },
            )
        )

        if not csrf_enforce:
            return await call_next(request)

        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return await call_next(request)

        path = request.url.path
        if not path.startswith("/api/v1") or path in exempt_paths:
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            return await call_next(request)

        # CSRF applies when cookie-auth mode is being used.
        has_auth_cookie = bool(request.cookies.get("access_token") or request.cookies.get("refresh_token"))
        if not has_auth_cookie:
            return await call_next(request)

        csrf_cookie = request.cookies.get(csrf_cookie_name)
        csrf_header = request.headers.get(csrf_header_name)
        if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
            return JSONResponse({"detail": "CSRF token missing or invalid"}, status_code=403)

        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_requests: int = 100, window_seconds: int = 60):
        super().__init__(app)
        self._max = max_requests
        self._window = window_seconds
        self._requests: dict[str, list[float]] = {}

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        times = self._requests.setdefault(client_ip, [])
        # Remove old entries
        times[:] = [t for t in times if now - t < self._window]
        if len(times) >= self._max:
            return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
        times.append(now)
        return await call_next(request)

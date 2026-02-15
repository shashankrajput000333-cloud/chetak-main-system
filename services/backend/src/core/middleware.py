"""Middleware for Backend API (Pod 5).

Includes:
  - Request logging with timing
  - Rate limiting (simple token bucket)
  - Request ID injection
  - Security headers (X-Frame-Options, HSTS, CSP, etc.)
  - Audit trail middleware
"""
from __future__ import annotations
import hmac
import logging
import time
import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response, JSONResponse

from .audit import AuditAction, audit_logger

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


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
        # HSTS -- 1 year
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "connect-src 'self' wss: ws:; "
            "font-src 'self'; "
            "frame-ancestors 'none'"
        )
        return response


class AuditMiddleware(BaseHTTPMiddleware):
    """Auto-audit sensitive API endpoints.

    Captures action from response headers set by endpoint handlers,
    or infers from the HTTP method and path.
    """

    _AUDIT_PATHS = {
        "/api/v1/auth/login": AuditAction.LOGIN,
        "/api/v1/auth/logout": AuditAction.LOGOUT,
        "/api/v1/auth/register": AuditAction.LOGIN,  # user_created
    }

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        method = request.method

        # Skip non-mutating
        if method in {"GET", "HEAD", "OPTIONS"}:
            return response

        client_ip = request.client.host if request.client else "unknown"
        request_id = getattr(request.state, "request_id", "")
        user_id = None
        username = ""

        # Try to get user from request state (set by auth dependency)
        user = getattr(request.state, "user", None)
        if user and isinstance(user, dict):
            username = user.get("sub", "")
            user_id = user.get("user_id")

        # Check explicit audit path match
        action = self._AUDIT_PATHS.get(path)
        if action:
            result = "success" if response.status_code < 400 else "failure"
            audit_logger.log(
                action=action,
                user_id=user_id,
                username=username,
                ip_address=client_ip,
                resource_type="auth",
                result=result,
                request_id=str(request_id),
            )
        elif "/orders" in path and method == "POST":
            audit_logger.log(
                action=AuditAction.ORDER_PLACED,
                user_id=user_id,
                username=username,
                ip_address=client_ip,
                resource_type="order",
                result="success" if response.status_code < 400 else "failure",
                request_id=str(request_id),
            )
        elif "/orders/" in path and method == "DELETE":
            order_id = path.rsplit("/", 1)[-1]
            audit_logger.log(
                action=AuditAction.ORDER_CANCELLED,
                user_id=user_id,
                username=username,
                ip_address=client_ip,
                resource_type="order",
                resource_id=order_id,
                result="success" if response.status_code < 400 else "failure",
                request_id=str(request_id),
            )
        elif "/strategies" in path and method in {"POST", "PATCH", "DELETE"}:
            action_map = {"POST": AuditAction.STRATEGY_DEPLOYED, "DELETE": AuditAction.STRATEGY_UNDEPLOYED, "PATCH": AuditAction.STRATEGY_MODIFIED}
            audit_logger.log(
                action=action_map[method],
                user_id=user_id,
                username=username,
                ip_address=client_ip,
                resource_type="strategy",
                result="success" if response.status_code < 400 else "failure",
                request_id=str(request_id),
            )

        return response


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


class IPWhitelistMiddleware(BaseHTTPMiddleware):
    """Block requests from non-whitelisted IPs on specified path prefixes."""

    def __init__(self, app, allowed_ips: set[str] | None = None, protected_prefixes: list[str] | None = None):
        super().__init__(app)
        self._allowed = allowed_ips or set()
        self._prefixes = protected_prefixes or ["/api/v1/admin"]

    async def dispatch(self, request: Request, call_next):
        if not self._allowed:
            return await call_next(request)

        path = request.url.path
        is_protected = any(path.startswith(p) for p in self._prefixes)
        if not is_protected:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        if client_ip not in self._allowed:
            logger.warning("IP whitelist blocked %s from %s", client_ip, path)
            return JSONResponse({"detail": "Access denied"}, status_code=403)
        return await call_next(request)


class ServiceAuthMiddleware(BaseHTTPMiddleware):
    """Authenticate internal service-to-service calls via X-API-Key header."""

    def __init__(self, app, protected_prefixes: list[str] | None = None):
        super().__init__(app)
        self._prefixes = protected_prefixes or ["/api/internal"]

    async def dispatch(self, request: Request, call_next):
        from .auth import verify_service_api_key

        path = request.url.path
        is_protected = any(path.startswith(p) for p in self._prefixes)
        if not is_protected:
            return await call_next(request)

        api_key = request.headers.get("X-API-Key", "")
        if not api_key:
            return JSONResponse({"detail": "API key required"}, status_code=401)

        service = verify_service_api_key(api_key)
        if not service:
            return JSONResponse({"detail": "Invalid API key"}, status_code=401)

        # Attach service identity to request state
        request.state.service_name = service
        return await call_next(request)

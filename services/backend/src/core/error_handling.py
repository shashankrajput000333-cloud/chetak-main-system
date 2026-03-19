"""Domain exception hierarchy and FastAPI exception handlers.

Services raise domain exceptions; FastAPI handlers translate them to
HTTP responses with consistent JSON structure::

    {
      "error": {
        "code": "STRATEGY_NOT_FOUND",
        "message": "Strategy xyz does not exist",
        "details": {}
      }
    }

Register handlers in ``main.py``::

    from src.core.error_handling import register_exception_handlers
    register_exception_handlers(app)
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import ORJSONResponse

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain Exception Hierarchy
# ---------------------------------------------------------------------------


class ChetakError(Exception):
    """Base exception for all domain errors.

    Parameters
    ----------
    code:
        Machine-readable error code (e.g. ``"STRATEGY_NOT_FOUND"``).
    message:
        Human-readable description.
    details:
        Optional structured payload (validation errors, field names, etc.).
    status_code:
        HTTP status code to use when rendering this as a response.
    """

    status_code: int = 500

    def __init__(
        self,
        code: str = "INTERNAL_ERROR",
        message: str = "An unexpected error occurred",
        details: dict[str, Any] | None = None,
        *,
        status_code: int | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = details or {}
        if status_code is not None:
            self.status_code = status_code
        super().__init__(message)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            payload["details"] = self.details
        return {"error": payload}


class NotFoundError(ChetakError):
    """Resource not found (HTTP 404)."""

    status_code = 404

    def __init__(
        self,
        resource: str = "Resource",
        identifier: str = "",
        **kwargs: Any,
    ) -> None:
        code = f"{resource.upper().replace(' ', '_')}_NOT_FOUND"
        message = f"{resource} not found"
        if identifier:
            message = f"{resource} '{identifier}' not found"
        super().__init__(code=code, message=message, **kwargs)


class ConflictError(ChetakError):
    """Resource conflict / duplicate (HTTP 409)."""

    status_code = 409

    def __init__(
        self,
        message: str = "Resource conflict",
        code: str = "CONFLICT",
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, **kwargs)


class ValidationError(ChetakError):
    """Business-rule validation failure (HTTP 422)."""

    status_code = 422

    def __init__(
        self,
        message: str = "Validation failed",
        code: str = "VALIDATION_ERROR",
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, **kwargs)


class AuthorizationError(ChetakError):
    """Insufficient permissions (HTTP 403)."""

    status_code = 403

    def __init__(
        self,
        message: str = "Insufficient permissions",
        code: str = "FORBIDDEN",
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, **kwargs)


class AuthenticationError(ChetakError):
    """Invalid or missing credentials (HTTP 401)."""

    status_code = 401

    def __init__(
        self,
        message: str = "Authentication required",
        code: str = "UNAUTHORIZED",
        **kwargs: Any,
    ) -> None:
        super().__init__(code=code, message=message, **kwargs)


class ExternalServiceError(ChetakError):
    """External dependency failure — broker, Redis, Kafka (HTTP 502)."""

    status_code = 502

    def __init__(
        self,
        service: str = "external service",
        message: str | None = None,
        **kwargs: Any,
    ) -> None:
        msg = message or f"{service} is unavailable"
        super().__init__(code="EXTERNAL_SERVICE_ERROR", message=msg, **kwargs)


class RateLimitError(ChetakError):
    """Rate limit exceeded (HTTP 429)."""

    status_code = 429

    def __init__(
        self,
        message: str = "Rate limit exceeded",
        **kwargs: Any,
    ) -> None:
        super().__init__(code="RATE_LIMIT_EXCEEDED", message=message, **kwargs)


class ServiceUnavailableError(ChetakError):
    """Service dependency not ready (HTTP 503)."""

    status_code = 503

    def __init__(
        self,
        message: str = "Service temporarily unavailable",
        **kwargs: Any,
    ) -> None:
        super().__init__(code="SERVICE_UNAVAILABLE", message=message, **kwargs)


# ---------------------------------------------------------------------------
# FastAPI Exception Handlers
# ---------------------------------------------------------------------------


async def _chetak_error_handler(_request: Request, exc: ChetakError) -> ORJSONResponse:
    """Convert domain exceptions to JSON responses."""
    if exc.status_code >= 500:
        logger.error("ChetakError %s: %s", exc.code, exc.message, exc_info=True)
    else:
        logger.info("ChetakError %s: %s", exc.code, exc.message)
    return ORJSONResponse(status_code=exc.status_code, content=exc.to_dict())


async def _unhandled_error_handler(_request: Request, exc: Exception) -> ORJSONResponse:
    """Catch-all for unhandled exceptions — prevents stack traces in responses."""
    logger.exception("Unhandled exception: %s", exc)
    return ORJSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
            }
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all exception handlers on the FastAPI application.

    Call this in ``main.py`` after creating the app::

        register_exception_handlers(app)
    """
    app.add_exception_handler(ChetakError, _chetak_error_handler)  # type: ignore[arg-type]
    # NOTE: Do NOT register a blanket Exception handler — FastAPI's built-in
    # handlers for RequestValidationError, HTTPException etc. should remain.
    # The catch-all is only for truly unexpected errors that bypass FastAPI.

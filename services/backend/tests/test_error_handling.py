"""Tests for domain exception hierarchy and error response format."""
from __future__ import annotations

import pytest

from src.core.error_handling import (
    AuthenticationError,
    AuthorizationError,
    ChetakError,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    RateLimitError,
    ServiceUnavailableError,
    ValidationError,
)


class TestChetakErrorHierarchy:
    """Verify exception classes produce correct codes and status codes."""

    def test_base_error_defaults(self):
        err = ChetakError()
        assert err.code == "INTERNAL_ERROR"
        assert err.status_code == 500
        assert err.message == "An unexpected error occurred"
        assert err.details == {}

    def test_base_error_custom(self):
        err = ChetakError(code="CUSTOM", message="boom", details={"field": "x"}, status_code=418)
        assert err.code == "CUSTOM"
        assert err.status_code == 418
        assert err.details == {"field": "x"}

    def test_to_dict(self):
        err = ChetakError(code="TEST", message="test msg")
        d = err.to_dict()
        assert d == {"error": {"code": "TEST", "message": "test msg"}}

    def test_to_dict_with_details(self):
        err = ChetakError(code="TEST", message="msg", details={"key": "val"})
        d = err.to_dict()
        assert d["error"]["details"] == {"key": "val"}

    def test_not_found_error(self):
        err = NotFoundError("Strategy", "abc-123")
        assert err.code == "STRATEGY_NOT_FOUND"
        assert err.status_code == 404
        assert "abc-123" in err.message

    def test_not_found_without_id(self):
        err = NotFoundError("Order")
        assert err.code == "ORDER_NOT_FOUND"
        assert err.message == "Order not found"

    def test_conflict_error(self):
        err = ConflictError("Duplicate order")
        assert err.status_code == 409
        assert err.code == "CONFLICT"

    def test_validation_error(self):
        err = ValidationError("Invalid quantity", details={"field": "quantity"})
        assert err.status_code == 422
        assert err.details == {"field": "quantity"}

    def test_authorization_error(self):
        err = AuthorizationError()
        assert err.status_code == 403
        assert err.code == "FORBIDDEN"

    def test_authentication_error(self):
        err = AuthenticationError()
        assert err.status_code == 401
        assert err.code == "UNAUTHORIZED"

    def test_external_service_error(self):
        err = ExternalServiceError("Redis")
        assert err.status_code == 502
        assert "Redis" in err.message

    def test_rate_limit_error(self):
        err = RateLimitError()
        assert err.status_code == 429
        assert err.code == "RATE_LIMIT_EXCEEDED"

    def test_service_unavailable_error(self):
        err = ServiceUnavailableError()
        assert err.status_code == 503
        assert err.code == "SERVICE_UNAVAILABLE"

    def test_inheritance(self):
        """All domain errors inherit from ChetakError."""
        for cls in [NotFoundError, ConflictError, ValidationError,
                    AuthorizationError, AuthenticationError,
                    ExternalServiceError, RateLimitError, ServiceUnavailableError]:
            assert issubclass(cls, ChetakError)

    def test_not_found_multi_word_resource(self):
        err = NotFoundError("Journal Entry", "42")
        assert err.code == "JOURNAL_ENTRY_NOT_FOUND"

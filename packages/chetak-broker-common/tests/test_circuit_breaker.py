"""Circuit breaker state transition tests."""

import time
from unittest.mock import patch

from chetak_broker_common.circuit_breaker import CircuitBreaker, CircuitBreakerConfig, CircuitState


def test_starts_closed() -> None:
    cb = CircuitBreaker()
    assert cb.state == CircuitState.CLOSED
    assert cb.allow_request()


def test_opens_after_threshold() -> None:
    cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=3))
    for _ in range(3):
        cb.record_failure()
    assert cb.state == CircuitState.OPEN
    assert not cb.allow_request()


def test_half_open_after_timeout() -> None:
    cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=2, recovery_timeout=0.01))
    cb.record_failure()
    cb.record_failure()
    assert cb.state == CircuitState.OPEN
    time.sleep(0.02)
    assert cb.state == CircuitState.HALF_OPEN
    assert cb.allow_request()


def test_half_open_to_closed() -> None:
    cb = CircuitBreaker(
        CircuitBreakerConfig(failure_threshold=2, recovery_timeout=0.01, half_open_requests=2)
    )
    cb.record_failure()
    cb.record_failure()
    time.sleep(0.02)
    assert cb.state == CircuitState.HALF_OPEN
    cb.record_success()
    cb.record_success()
    assert cb.state == CircuitState.CLOSED


def test_half_open_failure_reopens() -> None:
    cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=2, recovery_timeout=0.01))
    cb.record_failure()
    cb.record_failure()
    time.sleep(0.02)
    assert cb.state == CircuitState.HALF_OPEN
    cb.record_failure()
    assert cb.state == CircuitState.OPEN


def test_reset() -> None:
    cb = CircuitBreaker(CircuitBreakerConfig(failure_threshold=1))
    cb.record_failure()
    assert cb.state == CircuitState.OPEN
    cb.reset()
    assert cb.state == CircuitState.CLOSED
    assert cb.error_rate == 0.0


def test_error_rate() -> None:
    cb = CircuitBreaker()
    cb.record_success()
    cb.record_failure()
    assert abs(cb.error_rate - 0.5) < 0.01

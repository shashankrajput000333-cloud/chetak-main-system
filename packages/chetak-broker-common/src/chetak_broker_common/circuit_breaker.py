"""Circuit breaker for broker connections.

Source: MARKET_DATA_FEED_ARCHITECTURE.md, STRATEGY_ENGINE_ARCHITECTURE.md Section 9.4
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum


class CircuitState(str, Enum):
    CLOSED = "closed"           # Normal operation
    OPEN = "open"               # Failing, reject requests
    HALF_OPEN = "half_open"     # Testing recovery


@dataclass(slots=True)
class CircuitBreakerConfig:
    """Configuration for circuit breaker behaviour."""

    failure_threshold: int = 5          # consecutive failures to open
    recovery_timeout: float = 30.0      # seconds before half-open
    half_open_requests: int = 3         # successes needed to close
    error_rate_threshold: float = 0.10  # error rate to trigger open


class CircuitBreaker:
    """Circuit breaker with configurable thresholds.

    States:
        CLOSED -> (failures > threshold) -> OPEN
        OPEN -> (timeout elapsed) -> HALF_OPEN
        HALF_OPEN -> (successes >= half_open_requests) -> CLOSED
        HALF_OPEN -> (any failure) -> OPEN
    """

    def __init__(self, config: CircuitBreakerConfig | None = None) -> None:
        self._config = config or CircuitBreakerConfig()
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time = 0.0
        self._total_requests = 0
        self._total_failures = 0

    @property
    def state(self) -> CircuitState:
        """Current state, with automatic OPEN -> HALF_OPEN transition."""
        if self._state == CircuitState.OPEN:
            if time.monotonic() - self._last_failure_time >= self._config.recovery_timeout:
                self._state = CircuitState.HALF_OPEN
                self._success_count = 0
        return self._state

    @property
    def error_rate(self) -> float:
        if self._total_requests == 0:
            return 0.0
        return self._total_failures / self._total_requests

    def allow_request(self) -> bool:
        """Return True if the request should proceed."""
        return self.state != CircuitState.OPEN

    def record_success(self) -> None:
        """Record a successful request."""
        self._total_requests += 1
        self._failure_count = 0

        if self._state == CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= self._config.half_open_requests:
                self._state = CircuitState.CLOSED

    def record_failure(self) -> None:
        """Record a failed request."""
        self._total_requests += 1
        self._total_failures += 1
        self._failure_count += 1
        self._last_failure_time = time.monotonic()

        if self._state == CircuitState.HALF_OPEN:
            self._state = CircuitState.OPEN
        elif self._failure_count >= self._config.failure_threshold:
            self._state = CircuitState.OPEN

    def reset(self) -> None:
        """Reset to closed state."""
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._total_requests = 0
        self._total_failures = 0

    def get_status(self) -> dict:
        """Return status dict for monitoring."""
        return {
            "state": self.state.value,
            "error_rate": round(self.error_rate, 4),
            "failure_count": self._failure_count,
            "total_requests": self._total_requests,
        }

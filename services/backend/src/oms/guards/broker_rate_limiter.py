"""Broker-level rate limiter -- token-bucket per broker.

Prevents flooding broker APIs with rapid order submissions.
Each broker has configured limits (orders/sec, orders/min, burst).
Fail-closed: rejects order with OrderAck, never crashes.

Broker-specific defaults based on known API limits:
    Fyers:   8 req/s, 200 req/min
    Zerodha: 3 req/s, 100 req/min
    Shoonya: 5 req/s, 150 req/min
    Upstox:  5 req/s, 150 req/min
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from chetak_models.order import OrderAck, OrderRequest

from ..models import OrderAckFactory

logger = logging.getLogger(__name__)

__all__ = ["BrokerRateLimit", "BrokerRateLimiter"]


@dataclass(frozen=True, slots=True)
class BrokerRateLimit:
    """Rate limit configuration for a single broker."""

    broker_id: str
    max_orders_per_second: int
    max_orders_per_minute: int
    burst_size: int  # extra tokens above per-second rate


DEFAULT_LIMITS: dict[str, BrokerRateLimit] = {
    "fyers": BrokerRateLimit("fyers", max_orders_per_second=8, max_orders_per_minute=200, burst_size=3),
    "zerodha": BrokerRateLimit("zerodha", max_orders_per_second=3, max_orders_per_minute=100, burst_size=2),
    "shoonya": BrokerRateLimit("shoonya", max_orders_per_second=5, max_orders_per_minute=150, burst_size=3),
    "upstox": BrokerRateLimit("upstox", max_orders_per_second=5, max_orders_per_minute=150, burst_size=3),
}

# Fallback for unknown brokers
_DEFAULT_FALLBACK = BrokerRateLimit("_default", max_orders_per_second=5, max_orders_per_minute=150, burst_size=3)


class _TokenBucket:
    """Per-second token bucket with burst capacity."""

    __slots__ = ("_rate", "_burst", "_tokens", "_last_refill")

    def __init__(self, rate: int, burst: int) -> None:
        self._rate = rate
        self._burst = rate + burst
        self._tokens = float(self._burst)
        self._last_refill = time.monotonic()

    def consume(self) -> bool:
        """Try to consume one token. Returns True if allowed."""
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self._burst, self._tokens + elapsed * self._rate)
        self._last_refill = now

        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return True
        return False


class _MinuteCounter:
    """Sliding window counter for per-minute rate limiting."""

    __slots__ = ("_max", "_timestamps")

    def __init__(self, max_per_minute: int) -> None:
        self._max = max_per_minute
        self._timestamps: list[float] = []

    def check_and_record(self) -> bool:
        """Check if under limit and record timestamp. Returns True if allowed."""
        now = time.monotonic()
        cutoff = now - 60.0
        # Evict old timestamps
        self._timestamps = [t for t in self._timestamps if t > cutoff]
        if len(self._timestamps) >= self._max:
            return False
        self._timestamps.append(now)
        return True


class BrokerRateLimiter:
    """Token-bucket rate limiter per broker. Fail-closed (rejects order, not crash).

    Usage::

        limiter = BrokerRateLimiter()
        ack = limiter.check(request)
        if ack is not None:
            return ack  # rate limited
    """

    def __init__(self, limits: dict[str, BrokerRateLimit] | None = None) -> None:
        self._limits = limits or dict(DEFAULT_LIMITS)
        self._buckets: dict[str, _TokenBucket] = {}
        self._minute_counters: dict[str, _MinuteCounter] = {}

    def _get_limit(self, broker_id: str) -> BrokerRateLimit:
        return self._limits.get(broker_id, _DEFAULT_FALLBACK)

    def _get_bucket(self, broker_id: str) -> _TokenBucket:
        if broker_id not in self._buckets:
            limit = self._get_limit(broker_id)
            self._buckets[broker_id] = _TokenBucket(
                rate=limit.max_orders_per_second,
                burst=limit.burst_size,
            )
        return self._buckets[broker_id]

    def _get_minute_counter(self, broker_id: str) -> _MinuteCounter:
        if broker_id not in self._minute_counters:
            limit = self._get_limit(broker_id)
            self._minute_counters[broker_id] = _MinuteCounter(limit.max_orders_per_minute)
        return self._minute_counters[broker_id]

    def check(self, request: OrderRequest) -> OrderAck | None:
        """Returns rejection OrderAck if rate exceeded, None if OK."""
        broker_id = request.broker_id or "_default"

        # Check per-second bucket first (cheaper)
        bucket = self._get_bucket(broker_id)
        if not bucket.consume():
            from ..monitoring.business_metrics import broker_rate_limited
            broker_rate_limited.labels(broker=broker_id).inc()
            logger.warning(
                "Broker rate limited (per-second): broker=%s strategy=%s symbol=%s",
                broker_id, request.strategy_id, request.symbol,
            )
            return OrderAckFactory.rejected(
                request, f"broker_rate_limit: {broker_id} per-second limit exceeded",
            )

        # Check per-minute counter
        counter = self._get_minute_counter(broker_id)
        if not counter.check_and_record():
            from ..monitoring.business_metrics import broker_rate_limited
            broker_rate_limited.labels(broker=broker_id).inc()
            logger.warning(
                "Broker rate limited (per-minute): broker=%s strategy=%s symbol=%s",
                broker_id, request.strategy_id, request.symbol,
            )
            return OrderAckFactory.rejected(
                request, f"broker_rate_limit: {broker_id} per-minute limit exceeded",
            )

        return None

    def reset(self, broker_id: str | None = None) -> None:
        """Reset rate limit state. If broker_id is None, resets all."""
        if broker_id:
            self._buckets.pop(broker_id, None)
            self._minute_counters.pop(broker_id, None)
        else:
            self._buckets.clear()
            self._minute_counters.clear()

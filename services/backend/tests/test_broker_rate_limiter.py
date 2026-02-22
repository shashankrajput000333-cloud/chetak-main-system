"""Tests for BrokerRateLimiter (E1: Broker Rate Limiter)."""
from __future__ import annotations

import time
from decimal import Decimal
from unittest.mock import patch

import pytest

from src.oms.guards.broker_rate_limiter import (
    BrokerRateLimit,
    BrokerRateLimiter,
    DEFAULT_LIMITS,
    _MinuteCounter,
    _TokenBucket,
)
from chetak_models.order import OrderRequest
from chetak_models.enums import OrderSide, OrderType


def _make_request(broker_id: str = "fyers", symbol: str = "NSE:RELIANCE-EQ") -> OrderRequest:
    return OrderRequest(
        strategy_id="test_strat",
        symbol=symbol,
        side=OrderSide.BUY,
        quantity=10,
        price=Decimal("1500"),
        order_type=OrderType.LIMIT,
        broker_id=broker_id,
    )


class TestTokenBucket:
    def test_initial_tokens_allow_burst(self) -> None:
        bucket = _TokenBucket(rate=3, burst=2)
        # burst capacity = rate + burst = 5
        for _ in range(5):
            assert bucket.consume() is True
        assert bucket.consume() is False

    def test_refill_over_time(self) -> None:
        bucket = _TokenBucket(rate=10, burst=0)
        # Drain all tokens
        for _ in range(10):
            bucket.consume()
        assert bucket.consume() is False
        # Simulate time passing (refill)
        bucket._last_refill -= 0.5  # 0.5s * 10/s = 5 tokens
        assert bucket.consume() is True


class TestMinuteCounter:
    def test_allows_within_limit(self) -> None:
        counter = _MinuteCounter(max_per_minute=3)
        assert counter.check_and_record() is True
        assert counter.check_and_record() is True
        assert counter.check_and_record() is True
        assert counter.check_and_record() is False

    def test_evicts_old_timestamps(self) -> None:
        counter = _MinuteCounter(max_per_minute=2)
        assert counter.check_and_record() is True
        assert counter.check_and_record() is True
        assert counter.check_and_record() is False
        # Age out timestamps
        counter._timestamps = [time.monotonic() - 61.0, time.monotonic() - 61.0]
        assert counter.check_and_record() is True


class TestBrokerRateLimiter:
    def test_default_limits_loaded(self) -> None:
        limiter = BrokerRateLimiter()
        assert "fyers" in limiter._limits
        assert "zerodha" in limiter._limits
        assert limiter._limits["fyers"].max_orders_per_second == 8
        assert limiter._limits["zerodha"].max_orders_per_second == 3

    @patch("src.oms.monitoring.business_metrics.broker_rate_limited")
    def test_allows_normal_order(self, mock_metric) -> None:
        limiter = BrokerRateLimiter()
        req = _make_request("fyers")
        result = limiter.check(req)
        assert result is None  # allowed

    @patch("src.oms.monitoring.business_metrics.broker_rate_limited")
    def test_rejects_when_per_second_exceeded(self, mock_metric) -> None:
        limits = {"test": BrokerRateLimit("test", max_orders_per_second=2, max_orders_per_minute=100, burst_size=0)}
        limiter = BrokerRateLimiter(limits)
        req = _make_request("test")

        assert limiter.check(req) is None  # 1st
        assert limiter.check(req) is None  # 2nd
        ack = limiter.check(req)  # 3rd - should be rejected
        assert ack is not None
        assert ack.status == "rejected"
        assert "per-second" in ack.reason

    @patch("src.oms.monitoring.business_metrics.broker_rate_limited")
    def test_rejects_when_per_minute_exceeded(self, mock_metric) -> None:
        limits = {"test": BrokerRateLimit("test", max_orders_per_second=100, max_orders_per_minute=3, burst_size=100)}
        limiter = BrokerRateLimiter(limits)
        req = _make_request("test")

        assert limiter.check(req) is None  # 1
        assert limiter.check(req) is None  # 2
        assert limiter.check(req) is None  # 3
        ack = limiter.check(req)  # 4 - minute limit exceeded
        assert ack is not None
        assert ack.status == "rejected"
        assert "per-minute" in ack.reason

    @patch("src.oms.monitoring.business_metrics.broker_rate_limited")
    def test_unknown_broker_uses_fallback(self, mock_metric) -> None:
        limiter = BrokerRateLimiter()
        req = _make_request("unknown_broker_xyz")
        result = limiter.check(req)
        assert result is None  # fallback allows it

    @patch("src.oms.monitoring.business_metrics.broker_rate_limited")
    def test_empty_broker_id_uses_default(self, mock_metric) -> None:
        limiter = BrokerRateLimiter()
        req = _make_request("")
        result = limiter.check(req)
        assert result is None

    def test_reset_clears_specific_broker(self) -> None:
        limiter = BrokerRateLimiter()
        # Force creation of internal state
        limiter._get_bucket("fyers")
        limiter._get_minute_counter("fyers")
        assert "fyers" in limiter._buckets
        limiter.reset("fyers")
        assert "fyers" not in limiter._buckets
        assert "fyers" not in limiter._minute_counters

    def test_reset_all(self) -> None:
        limiter = BrokerRateLimiter()
        limiter._get_bucket("fyers")
        limiter._get_bucket("zerodha")
        limiter.reset()
        assert len(limiter._buckets) == 0

    @patch("src.oms.monitoring.business_metrics.broker_rate_limited")
    def test_independent_broker_buckets(self, mock_metric) -> None:
        """Different brokers have independent rate limits."""
        limits = {
            "a": BrokerRateLimit("a", max_orders_per_second=1, max_orders_per_minute=100, burst_size=0),
            "b": BrokerRateLimit("b", max_orders_per_second=1, max_orders_per_minute=100, burst_size=0),
        }
        limiter = BrokerRateLimiter(limits)

        req_a = _make_request("a")
        req_b = _make_request("b")

        assert limiter.check(req_a) is None  # a: 1st
        assert limiter.check(req_a) is not None  # a: exceeded
        assert limiter.check(req_b) is None  # b: still has capacity

    def test_custom_limits(self) -> None:
        custom = {"custom_broker": BrokerRateLimit("custom_broker", max_orders_per_second=1, max_orders_per_minute=10, burst_size=0)}
        limiter = BrokerRateLimiter(limits=custom)
        assert "custom_broker" in limiter._limits
        assert "fyers" not in limiter._limits

# services/feed-processor/tests/test_tick_validation.py
"""Direct tests for processor._validate_tick() -- previously zero coverage."""
from __future__ import annotations

import time

import pytest

from src.models import NormalizedTick
from src.processing.processor import OptimizedFeedProcessor


def _make_tick(
    symbol: str = "NSE:RELIANCE",
    price: float = 2500.0,
    volume: int = 100000,
    timestamp: int | None = None,
    bid: float = 0.0,
    ask: float = 0.0,
    instrument_type: str = "",
    exchange: str = "",
    prev_close: float = 0.0,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=timestamp or int(time.time() * 1000),
        price=price,
        volume=volume,
        bid=bid,
        ask=ask,
        broker="test",
        instrument_type=instrument_type,
        exchange=exchange,
        prev_close=prev_close,
    )


@pytest.fixture
def processor():
    """Minimal processor for validation testing."""
    p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
    p._last_prices = {}
    p._max_price_deviation_pct = 20.0
    p._instrument_cache = None
    p._regime_multipliers = {}
    return p


class TestBasicValidation:
    """Existing checks: price, volume, timestamp, bid/ask."""

    def test_valid_tick_passes(self, processor) -> None:
        tick = _make_tick()
        assert processor._validate_tick(tick) is True

    def test_negative_price_rejected(self, processor) -> None:
        tick = _make_tick(price=-100.0)
        assert processor._validate_tick(tick) is False

    def test_zero_price_rejected(self, processor) -> None:
        tick = _make_tick(price=0.0)
        assert processor._validate_tick(tick) is False

    def test_negative_volume_rejected(self, processor) -> None:
        tick = _make_tick(volume=-1)
        assert processor._validate_tick(tick) is False

    def test_future_timestamp_rejected(self, processor) -> None:
        future_ms = int(time.time() * 1000) + 60_000  # 1 min ahead
        tick = _make_tick(timestamp=future_ms)
        assert processor._validate_tick(tick) is False

    def test_clock_skew_tolerance_5s(self, processor) -> None:
        """Ticks 4s in the future should pass (5s tolerance)."""
        near_future_ms = int(time.time() * 1000) + 4_000
        tick = _make_tick(timestamp=near_future_ms)
        assert processor._validate_tick(tick) is True

    def test_bid_gt_ask_rejected(self, processor) -> None:
        tick = _make_tick(bid=2500.0, ask=2499.0)
        assert processor._validate_tick(tick) is False

    def test_bid_eq_ask_passes(self, processor) -> None:
        tick = _make_tick(bid=2500.0, ask=2500.0)
        assert processor._validate_tick(tick) is True


class TestAssetClassDeviation:
    """Per-asset-class deviation thresholds (new behavior)."""

    def test_equity_large_cap_10pct_threshold(self, processor) -> None:
        """First tick sets baseline, second tick >10% is rejected."""
        processor._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(
            symbol="NSE:RELIANCE",
            price=2800.0,
            instrument_type="EQ",
            exchange="NSE",
        )  # 12% deviation
        assert processor._validate_tick(tick) is False

    def test_equity_large_cap_within_threshold(self, processor) -> None:
        processor._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(
            symbol="NSE:RELIANCE",
            price=2700.0,
            instrument_type="EQ",
            exchange="NSE",
        )  # 8% deviation
        assert processor._validate_tick(tick) is True

    def test_penny_option_500pct_threshold(self, processor) -> None:
        """Penny options (price <=5) allow up to 500% deviation."""
        processor._last_prices["NFO:NIFTY25MAR25000CE"] = 2.0
        tick = _make_tick(
            symbol="NFO:NIFTY25MAR25000CE",
            price=10.0,
            instrument_type="CE",
            exchange="NFO",
        )  # 400% deviation
        assert processor._validate_tick(tick) is True

    def test_index_5pct_threshold(self, processor) -> None:
        processor._last_prices["NSE:NIFTY 50"] = 25000.0
        tick = _make_tick(
            symbol="NSE:NIFTY 50",
            price=26500.0,
            instrument_type="EQ",
            exchange="NSE",
        )  # 6% deviation
        assert processor._validate_tick(tick) is False

    def test_no_instrument_type_falls_back_to_default(self, processor) -> None:
        """When instrument_type is empty, use old-style detection."""
        processor._last_prices["NSE:UNKNOWN"] = 100.0
        tick = _make_tick(symbol="NSE:UNKNOWN", price=125.0)  # 25% deviation
        assert processor._validate_tick(tick) is False

    def test_first_tick_always_passes(self, processor) -> None:
        """No prior price -> no deviation check."""
        tick = _make_tick(symbol="NSE:NEW_SYMBOL", price=9999.0)
        assert processor._validate_tick(tick) is True

    def test_currency_3pct_threshold(self, processor) -> None:
        processor._last_prices["CDS:USDINR25MARFUT"] = 83.50
        tick = _make_tick(
            symbol="CDS:USDINR25MARFUT",
            price=86.50,
            instrument_type="FUT",
            exchange="CDS",
        )  # ~3.6%
        assert processor._validate_tick(tick) is False


class TestDualAnchorValidation:
    """Validate vs both prev_close AND prev_tick (dual-anchor)."""

    def test_vs_prev_close_large_gap_rejected(self, processor) -> None:
        """If tick deviates >20% from prev_close, reject even if close to prev_tick."""
        processor._last_prices["NSE:RELIANCE"] = 3000.0  # prev tick
        tick = _make_tick(
            symbol="NSE:RELIANCE",
            price=3050.0,
            prev_close=2500.0,  # 22% above prev_close
            instrument_type="EQ",
            exchange="NSE",
        )
        # 1.6% from prev_tick (OK) but 22% from prev_close (suspicious)
        assert processor._validate_tick(tick) is False

    def test_vs_prev_close_within_range_passes(self, processor) -> None:
        processor._last_prices["NSE:RELIANCE"] = 2550.0
        tick = _make_tick(
            symbol="NSE:RELIANCE",
            price=2600.0,
            prev_close=2500.0,
            instrument_type="EQ",
            exchange="NSE",
        )
        # 4% from prev_close, 2% from prev_tick -> both OK
        assert processor._validate_tick(tick) is True

    def test_prev_close_zero_skips_check(self, processor) -> None:
        """If prev_close is 0 (not enriched), only check vs prev_tick."""
        processor._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(
            symbol="NSE:RELIANCE",
            price=2520.0,
            prev_close=0.0,
            instrument_type="EQ",
            exchange="NSE",
        )
        assert processor._validate_tick(tick) is True

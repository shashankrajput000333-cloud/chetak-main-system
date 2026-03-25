"""Tests for regime-aware deviation thresholds in the processor."""
from __future__ import annotations

import pytest
from chetak_config_common.clock import now_ms

from src.models import NormalizedTick
from src.processing.processor import OptimizedFeedProcessor


def _make_tick(symbol: str = "NSE:RELIANCE", price: float = 2500.0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=now_ms(),
        price=price,
        volume=100000,
        broker="test",
        instrument_type="EQ",
        exchange="NSE",
    )


@pytest.fixture
def processor_with_regime():
    p = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
    p._last_prices = {}
    p._max_price_deviation_pct = 20.0
    p._instrument_cache = None
    p._regime_multipliers = {}
    return p


class TestRegimeMultiplier:
    def test_normal_regime_no_multiplier(self, processor_with_regime) -> None:
        p = processor_with_regime
        p._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(price=2800.0)  # 12% — exceeds 10% EQ_LARGE threshold
        assert p._validate_tick(tick) is False

    def test_crisis_regime_doubles_threshold(self, processor_with_regime) -> None:
        p = processor_with_regime
        p._regime_multipliers["NSE:RELIANCE"] = 2.0  # CRISIS
        p._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(price=2800.0)  # 12% — under 20% (10% × 2.0)
        assert p._validate_tick(tick) is True

    def test_high_vol_regime_1_5x_threshold(self, processor_with_regime) -> None:
        p = processor_with_regime
        p._regime_multipliers["NSE:RELIANCE"] = 1.5  # HIGH_VOL
        p._last_prices["NSE:RELIANCE"] = 2500.0
        tick = _make_tick(price=2850.0)  # 14% — under 15% (10% × 1.5)
        assert p._validate_tick(tick) is True

    def test_regime_multiplier_per_symbol(self, processor_with_regime) -> None:
        p = processor_with_regime
        p._regime_multipliers["NSE:RELIANCE"] = 2.0
        # NSE:TCS has no multiplier → default 1.0
        p._last_prices["NSE:TCS"] = 3500.0
        tick = _make_tick(symbol="NSE:TCS", price=3900.0)  # ~11.4%
        assert p._validate_tick(tick) is False

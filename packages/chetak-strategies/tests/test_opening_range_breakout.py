"""Tests for Opening Range Breakout (ORB) Strategy.

Phase 1: Builds opening range from first N minutes of ticks.
Phase 2: BUY above range_high, SELL below range_low with volume + ADX filters.
Max 1 trade per symbol per day.
"""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.opening_range_breakout import (
    OpeningRangeBreakoutStrategy,
)

# Timestamps: 09:15 IST on 2025-03-06 in epoch ms
_T_0915 = 1_741_228_500_000
_T_0920 = _T_0915 + 300_000
_T_0930 = _T_0915 + 900_000
_T_0935 = _T_0915 + 1_200_000

_SYM = "NSE:RELIANCE-EQ"


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_orb",
        name="Test ORB",
        strategy_type="opening_range_breakout",
        symbols=[_SYM],
        params=params or {},
    )


def _tick(
    symbol: str = _SYM,
    price: float = 100.0,
    volume: int = 1000,
    timestamp: int = _T_0935,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol, timestamp=timestamp, price=price, volume=volume
    )


def _indicators(
    volume_ratio: float = 2.0, adx: float = 25.0
) -> dict[str, float]:
    return {
        "volume_ratio": volume_ratio,
        "adx_14": adx,
        "atr_14": 1.5,
    }


def _setup_range(
    s: OpeningRangeBreakoutStrategy,
    *,
    high: float = 100.5,
    low: float = 100.0,
) -> None:
    """Pre-set the opening range so tests skip Phase 1."""
    s._range_high[_SYM] = high
    s._range_low[_SYM] = low
    s._range_set[_SYM] = True
    s._range_start_ts[_SYM] = _T_0915


class TestORBRangeBuilding:
    def test_range_established_from_ticks(self) -> None:
        """First 15 minutes of ticks set _range_high and _range_low."""
        s = OpeningRangeBreakoutStrategy()
        s.on_start(_config())

        # First tick establishes range start
        s.on_tick(_tick(price=100.0, timestamp=_T_0915))
        assert s._range_high[_SYM] == 100.0
        assert s._range_low[_SYM] == 100.0
        assert s._range_set.get(_SYM) is not True

        # Higher tick updates high
        s.on_tick(_tick(price=102.0, timestamp=_T_0920))
        assert s._range_high[_SYM] == 102.0
        assert s._range_low[_SYM] == 100.0

        # Lower tick updates low
        s.on_tick(_tick(price=99.0, timestamp=_T_0920 + 60_000))
        assert s._range_high[_SYM] == 102.0
        assert s._range_low[_SYM] == 99.0

        # After 15 minutes, range is set
        s.on_tick(_tick(price=100.5, timestamp=_T_0930))
        assert s._range_set[_SYM] is True

    def test_no_signal_during_range_building(self) -> None:
        """on_tick returns None during the range-building phase."""
        s = OpeningRangeBreakoutStrategy()
        s.on_start(_config())

        result = s.on_tick(_tick(price=100.0, timestamp=_T_0915))
        assert result is None

        result = s.on_tick(_tick(price=105.0, timestamp=_T_0920))
        assert result is None


class TestORBBreakoutSignals:
    def test_buy_on_breakout_above_range(self) -> None:
        """Price > range_high with volume + ADX = BUY signal."""
        s = OpeningRangeBreakoutStrategy()
        s.on_start(_config())
        _setup_range(s)
        s._indicator_state = _indicators(volume_ratio=2.0, adx=25.0)

        signal = s.on_tick(_tick(price=101.0, timestamp=_T_0935))

        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 101.0
        assert 0.5 <= signal.confidence <= 1.0
        assert signal.metadata["range_high"] == 100.5
        assert signal.metadata["range_low"] == 100.0
        assert signal.metadata["stop"] == 100.0
        assert signal.metadata["target"] == 101.0 + 0.5 * 2.0  # range_width * target_multiple

    def test_sell_on_breakdown_below_range(self) -> None:
        """Price < range_low with volume + ADX = SELL signal."""
        s = OpeningRangeBreakoutStrategy()
        s.on_start(_config())
        _setup_range(s)
        s._indicator_state = _indicators(volume_ratio=2.0, adx=25.0)

        signal = s.on_tick(_tick(price=99.5, timestamp=_T_0935))

        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 99.5
        assert 0.5 <= signal.confidence <= 1.0
        assert signal.metadata["stop"] == 100.5
        assert signal.metadata["target"] == 99.5 - 0.5 * 2.0


class TestORBFilters:
    def test_no_signal_when_range_too_wide(self) -> None:
        """Range > max_range_pct suppresses signals."""
        s = OpeningRangeBreakoutStrategy()
        s.on_start(_config({"max_range_pct": 1.5}))
        # Range of 5% (100 to 105) exceeds 1.5% max
        _setup_range(s, high=105.0, low=100.0)
        s._indicator_state = _indicators(volume_ratio=2.0, adx=25.0)

        assert s.on_tick(_tick(price=106.0, timestamp=_T_0935)) is None

    def test_no_signal_when_range_too_narrow(self) -> None:
        """Range < min_range_pct suppresses signals."""
        s = OpeningRangeBreakoutStrategy()
        s.on_start(_config({"min_range_pct": 0.2}))
        # Range of ~0.1% (100.0 to 100.1)
        _setup_range(s, high=100.1, low=100.0)
        s._indicator_state = _indicators(volume_ratio=2.0, adx=25.0)

        assert s.on_tick(_tick(price=100.2, timestamp=_T_0935)) is None

    def test_no_signal_when_volume_below_threshold(self) -> None:
        """Low volume_ratio suppresses breakout signal."""
        s = OpeningRangeBreakoutStrategy()
        s.on_start(_config())
        _setup_range(s)
        s._indicator_state = _indicators(volume_ratio=1.0, adx=25.0)

        assert s.on_tick(_tick(price=101.0, timestamp=_T_0935)) is None

    def test_max_one_trade_per_symbol_per_day(self) -> None:
        """After first trade, further breakouts for same symbol are blocked."""
        s = OpeningRangeBreakoutStrategy()
        s.on_start(_config())
        _setup_range(s)
        s._indicator_state = _indicators(volume_ratio=2.0, adx=25.0)

        # First trade succeeds
        signal = s.on_tick(_tick(price=101.0, timestamp=_T_0935))
        assert signal is not None

        # Second attempt blocked
        assert s.on_tick(_tick(price=101.5, timestamp=_T_0935 + 60_000)) is None


class TestORBRegistry:
    def test_registered(self) -> None:
        from chetak_strategies.registry import get_strategy

        assert get_strategy("opening_range_breakout") is OpeningRangeBreakoutStrategy

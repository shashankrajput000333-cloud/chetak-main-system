"""Tests for Gap-and-Go Strategy.

Trades continuation after pre-open auction gap.
Requires daily OHLC, gap within bounds, hold period, volume filter.
Max 1 trade per symbol per day.
"""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.gap_and_go import GapAndGoStrategy

# Timestamps: 09:15 IST on 2025-03-06 in epoch ms
_T_0915 = 1_741_228_500_000
_T_0920 = _T_0915 + 300_000  # +5 min
_T_1100 = _T_0915 + 6_300_000  # +105 min (past 45-min window)

_SYM = "NSE:RELIANCE-EQ"


class _FakeDaily:
    def __init__(self, close: float = 100.0, high: float = 105.0, low: float = 95.0) -> None:
        self.close = close
        self.high = high
        self.low = low
        self.open = close


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_gap",
        name="Test Gap-and-Go",
        strategy_type="gap_and_go",
        symbols=[_SYM],
        params=params or {},
    )


def _tick(
    symbol: str = _SYM,
    price: float = 100.0,
    volume: int = 1000,
    timestamp: int = _T_0915,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol, timestamp=timestamp, price=price, volume=volume
    )


def _indicators(volume_ratio: float = 2.0) -> dict[str, float]:
    return {"volume_ratio": volume_ratio}


class TestGapAndGoBuy:
    def test_buy_on_gap_up_that_holds(self) -> None:
        """Gap up >1% that holds after 5 min produces BUY signal."""
        s = GapAndGoStrategy()
        s.on_start(_config())
        s._daily_ohlc = _FakeDaily(close=100.0)

        # First tick at 102 = 2% gap up
        result = s.on_tick(_tick(price=102.0, timestamp=_T_0915))
        assert result is None  # first tick just records

        # After hold period, gap holds at 102.5
        s._indicator_state = _indicators(volume_ratio=2.0)
        signal = s.on_tick(_tick(price=102.5, timestamp=_T_0920))

        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 102.5
        assert signal.metadata["gap_pct"] == 2.0


class TestGapAndGoSell:
    def test_sell_on_gap_down(self) -> None:
        """Gap down >1% that holds after 5 min produces SELL signal."""
        s = GapAndGoStrategy()
        s.on_start(_config())
        s._daily_ohlc = _FakeDaily(close=100.0)

        # First tick at 98 = -2% gap down
        s.on_tick(_tick(price=98.0, timestamp=_T_0915))

        s._indicator_state = _indicators(volume_ratio=2.0)
        signal = s.on_tick(_tick(price=97.5, timestamp=_T_0920))

        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 97.5
        assert signal.metadata["gap_pct"] == -2.0


class TestGapAndGoFilters:
    def test_no_signal_gap_too_small(self) -> None:
        """Gap <1% (min_gap_pct) produces no signal."""
        s = GapAndGoStrategy()
        s.on_start(_config())
        s._daily_ohlc = _FakeDaily(close=100.0)

        # 0.5% gap — too small
        s.on_tick(_tick(price=100.5, timestamp=_T_0915))

        s._indicator_state = _indicators(volume_ratio=2.0)
        assert s.on_tick(_tick(price=100.5, timestamp=_T_0920)) is None

    def test_no_signal_gap_too_large(self) -> None:
        """Gap >5% (max_gap_pct) produces no signal."""
        s = GapAndGoStrategy()
        s.on_start(_config())
        s._daily_ohlc = _FakeDaily(close=100.0)

        # 6% gap — too large
        s.on_tick(_tick(price=106.0, timestamp=_T_0915))

        s._indicator_state = _indicators(volume_ratio=2.0)
        assert s.on_tick(_tick(price=106.0, timestamp=_T_0920)) is None

    def test_no_signal_gap_fills_over_50pct(self) -> None:
        """Gap that retraces >50% produces no signal."""
        s = GapAndGoStrategy()
        s.on_start(_config())
        s._daily_ohlc = _FakeDaily(close=100.0)

        # 2% gap up (first price = 102)
        s.on_tick(_tick(price=102.0, timestamp=_T_0915))

        # Price reverts to 100.9 — gap was 2.0, now only 0.9 remaining
        # fill_ratio = 0.9 / 2.0 = 0.45 < 0.5 => gap filled
        s._indicator_state = _indicators(volume_ratio=2.0)
        assert s.on_tick(_tick(price=100.9, timestamp=_T_0920)) is None

    def test_no_signal_after_time_window(self) -> None:
        """No signal after max_entry_offset_ms (45 min)."""
        s = GapAndGoStrategy()
        s.on_start(_config())
        s._daily_ohlc = _FakeDaily(close=100.0)

        # 2% gap up
        s.on_tick(_tick(price=102.0, timestamp=_T_0915))

        s._indicator_state = _indicators(volume_ratio=2.0)
        assert s.on_tick(_tick(price=102.5, timestamp=_T_1100)) is None

    def test_no_signal_without_daily_ohlc(self) -> None:
        """Without _daily_ohlc set, returns None."""
        s = GapAndGoStrategy()
        s.on_start(_config())
        # Do NOT set _daily_ohlc

        assert s.on_tick(_tick(price=102.0, timestamp=_T_0915)) is None


class TestGapAndGoMetadata:
    def test_stop_at_50pct_gap_fill(self) -> None:
        """Stop price is at 50% gap fill level."""
        s = GapAndGoStrategy()
        s.on_start(_config())
        s._daily_ohlc = _FakeDaily(close=100.0)

        # 2% gap up: first_price=102, gap_size=2.0
        s.on_tick(_tick(price=102.0, timestamp=_T_0915))

        s._indicator_state = _indicators(volume_ratio=2.0)
        signal = s.on_tick(_tick(price=102.5, timestamp=_T_0920))

        assert signal is not None
        # stop = prev_close + gap_size * 0.5 = 100 + 2.0 * 0.5 = 101.0
        assert signal.metadata["stop"] == 101.0


class TestGapAndGoRegistry:
    def test_registered(self) -> None:
        from chetak_strategies.registry import get_strategy

        assert get_strategy("gap_and_go") is GapAndGoStrategy

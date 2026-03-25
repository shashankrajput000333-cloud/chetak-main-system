"""Tests for StopManager and stop types."""
from __future__ import annotations

import time

import pytest
from chetak_config_common.clock import now_ms

from src.models import NormalizedTick, SignalType
from src.risk.stop_manager import StopManager, StopOrder, StopType


def _tick(symbol: str = "NSE:REL", price: float = 100.0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol, timestamp=now_ms(),
        price=price, volume=1000,
    )


class TestFixedStop:
    def test_long_stop_triggered(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.FIXED, stop_price=95.0,
        ))
        # Price above stop -> no trigger
        signal = mgr.check(_tick(price=100.0), "s1")
        assert signal is None

        # Price at stop -> triggered
        signal = mgr.check(_tick(price=95.0), "s1")
        assert signal is not None
        assert signal.signal_type == SignalType.SELL

    def test_short_stop_triggered(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="SELL",
            stop_type=StopType.FIXED, stop_price=105.0,
        ))
        signal = mgr.check(_tick(price=100.0), "s1")
        assert signal is None

        signal = mgr.check(_tick(price=106.0), "s1")
        assert signal is not None
        assert signal.signal_type == SignalType.BUY

    def test_stop_removes_all_after_trigger(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.FIXED, stop_price=95.0,
        ))
        mgr.check(_tick(price=90.0), "s1")
        # After trigger, stops should be removed
        assert len(mgr.get_active_stops("s1")) == 0


class TestTrailingPctStop:
    def test_trailing_stop_follows_price_up(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.TRAILING_PCT, trail_pct=2.0,
            highest_price=100.0,
        ))
        # Price goes up -> stop moves up
        signal = mgr.check(_tick(price=110.0), "s1")
        assert signal is None
        stops = mgr.get_active_stops("s1")
        assert stops[0].highest_price == 110.0
        assert stops[0].current_stop == pytest.approx(110 * 0.98)

    def test_trailing_stop_triggers_on_drop(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.TRAILING_PCT, trail_pct=5.0,
            highest_price=100.0,
        ))
        # Push price up
        mgr.check(_tick(price=120.0), "s1")
        # Now drop below trailing stop: 120 * 0.95 = 114
        signal = mgr.check(_tick(price=113.0), "s1")
        assert signal is not None
        assert signal.signal_type == SignalType.SELL

    def test_trailing_stop_short(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="SELL",
            stop_type=StopType.TRAILING_PCT, trail_pct=3.0,
            lowest_price=100.0,
        ))
        # Price goes down -> stop moves down
        signal = mgr.check(_tick(price=90.0), "s1")
        assert signal is None
        stops = mgr.get_active_stops("s1")
        assert stops[0].lowest_price == 90.0
        # Trigger: price rises above 90 * 1.03 = 92.7
        signal = mgr.check(_tick(price=93.0), "s1")
        assert signal is not None
        assert signal.signal_type == SignalType.BUY


class TestTrailingATRStop:
    def test_trailing_atr_long(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.TRAILING_ATR, trail_atr_mult=2.0,
            highest_price=100.0,
        ))
        atr = 5.0
        # Price at 110 -> stop = 110 - 2*5 = 100
        signal = mgr.check(_tick(price=110.0), "s1", atr=atr)
        assert signal is None

        # Drop to 99 -> below 100 -> triggered
        signal = mgr.check(_tick(price=99.0), "s1", atr=atr)
        assert signal is not None
        assert signal.signal_type == SignalType.SELL

    def test_trailing_atr_zero_atr_no_trigger(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.TRAILING_ATR, trail_atr_mult=2.0,
        ))
        signal = mgr.check(_tick(price=50.0), "s1", atr=0.0)
        assert signal is None


class TestTimeBasedStop:
    def test_time_stop_not_expired(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.TIME_BASED,
            entry_time=time.monotonic(),
            max_hold_seconds=3600,
        ))
        signal = mgr.check(_tick(price=100.0), "s1")
        assert signal is None

    def test_time_stop_expired(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.TIME_BASED,
            entry_time=time.monotonic() - 7200,
            max_hold_seconds=3600,
        ))
        signal = mgr.check(_tick(price=100.0), "s1")
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.metadata["stop_type"] == "time_based"


class TestChandelierStop:
    def test_chandelier_long(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.CHANDELIER, trail_atr_mult=3.0,
            highest_price=100.0,
        ))
        atr = 5.0
        # High at 120 -> stop = 120 - 3*5 = 105
        mgr.check(_tick(price=120.0), "s1", atr=atr)
        signal = mgr.check(_tick(price=104.0), "s1", atr=atr)
        assert signal is not None
        assert signal.signal_type == SignalType.SELL


class TestStopManagerOperations:
    def test_remove_stops(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.FIXED, stop_price=90.0,
        ))
        assert len(mgr.get_active_stops("s1")) == 1
        mgr.remove_stops("s1", "NSE:REL")
        assert len(mgr.get_active_stops("s1")) == 0

    def test_remove_all_for_strategy(self) -> None:
        mgr = StopManager()
        for sym in ["X", "Y", "Z"]:
            mgr.add_stop(StopOrder(
                strategy_id="s1", symbol=sym, side="BUY",
                stop_type=StopType.FIXED, stop_price=90.0,
            ))
        mgr.add_stop(StopOrder(
            strategy_id="s2", symbol="X", side="BUY",
            stop_type=StopType.FIXED, stop_price=90.0,
        ))
        mgr.remove_all_for_strategy("s1")
        assert len(mgr.get_active_stops("s1")) == 0
        assert len(mgr.get_active_stops("s2")) == 1

    def test_check_no_stops(self) -> None:
        mgr = StopManager()
        signal = mgr.check(_tick(), "s1")
        assert signal is None

    def test_multiple_stops_first_triggers(self) -> None:
        mgr = StopManager()
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.FIXED, stop_price=95.0,
        ))
        mgr.add_stop(StopOrder(
            strategy_id="s1", symbol="NSE:REL", side="BUY",
            stop_type=StopType.FIXED, stop_price=90.0,
        ))
        # First stop at 95 triggers first
        signal = mgr.check(_tick(price=94.0), "s1")
        assert signal is not None
        # All stops should be removed after trigger
        assert len(mgr.get_active_stops("s1")) == 0

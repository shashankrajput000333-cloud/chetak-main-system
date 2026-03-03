"""Tests for MWCBMonitor — SEBI Market-Wide Circuit Breaker rules.

TDD: 4 tests covering each MWCB level, time-of-day logic, resume after halt,
and no-halt for L1 after 14:30.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.services.mwcb_monitor import MWCBMonitor

IST = timezone(timedelta(hours=5, minutes=30))


def _ist(hour: int, minute: int = 0, second: int = 0) -> datetime:
    """Build IST datetime for 2026-03-03."""
    return datetime(2026, 3, 3, hour, minute, second, tzinfo=IST)


class TestMWCBLevels:
    """Test each MWCB level with time-of-day halt durations."""

    def test_l1_before_1300_halts_45min(self) -> None:
        """L1: 10% decline before 13:00 -> 45 min halt + 15 min pre-open."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        tick_time = _ist(10, 30)  # 10:30 IST — before 13:00
        nifty_price = 17900.0  # 10.5% decline

        state = monitor.on_tick(nifty_price, tick_time)

        assert state.level == 1
        assert state.is_halted is True
        assert state.halt_until == tick_time + timedelta(minutes=60)  # 45 + 15
        assert state.decline_pct == pytest.approx(-10.5)

    def test_l2_between_1300_and_1430_halts_45min(self) -> None:
        """L2: 15% decline between 13:00-14:30 -> 45 min halt + 15 min pre-open."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        # First trigger L1 before L2 (levels are sequential)
        l1_time = _ist(12, 0)
        monitor.on_tick(17900.0, l1_time)  # 10.5% decline -> L1

        # Now trigger L2
        tick_time = _ist(13, 30)  # between 13:00 and 14:30
        nifty_price = 16800.0  # 16% decline

        state = monitor.on_tick(nifty_price, tick_time)

        assert state.level == 2
        assert state.is_halted is True
        assert state.halt_until == tick_time + timedelta(minutes=60)  # 45 + 15
        assert state.decline_pct == pytest.approx(-16.0)

    def test_l3_any_time_halts_remainder_of_day(self) -> None:
        """L3: 20% decline at any time -> halt for remainder of day."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        # Trigger L1 at 10:00 -> halt until 11:00
        monitor.on_tick(17900.0, _ist(10, 0))  # 10.5% -> L1

        # Trigger L2 at 11:05 (after L1 halt expired) -> halt until 13:05
        monitor.on_tick(16800.0, _ist(11, 5))  # 16% -> L2

        # Trigger L3 at 13:10 (after L2 halt expired)
        tick_time = _ist(13, 10)
        nifty_price = 15800.0  # 21% decline

        state = monitor.on_tick(nifty_price, tick_time)

        assert state.level == 3
        assert state.is_halted is True
        # Remainder of day = 15:30 IST (market close)
        expected_halt_until = _ist(15, 30)
        assert state.halt_until == expected_halt_until
        assert state.decline_pct == pytest.approx(-21.0)

    def test_l1_after_1430_no_halt(self) -> None:
        """L1: 10% decline after 14:30 -> no halt per SEBI rules."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        tick_time = _ist(14, 45)  # after 14:30
        nifty_price = 17900.0  # 10.5% decline

        state = monitor.on_tick(nifty_price, tick_time)

        # L1 triggered but no halt after 14:30
        assert state.level == 1
        assert state.is_halted is False
        assert state.halt_until is None
        assert state.decline_pct == pytest.approx(-10.5)


class TestMWCBResume:
    """Test resume after halt_until passed."""

    def test_resume_after_halt_expires(self) -> None:
        """After halt_until has passed, is_halted should be False."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        # Trigger L1 at 10:30 -> halt until 11:30
        state1 = monitor.on_tick(17900.0, _ist(10, 30))
        assert state1.is_halted is True
        assert state1.halt_until == _ist(11, 30)

        # Tick arrives at 11:45 (after halt expired), price recovered a bit
        state2 = monitor.on_tick(18500.0, _ist(11, 45))

        # L1 already triggered, price still down 7.5% but below L2 threshold
        assert state2.level == 1
        assert state2.is_halted is False
        assert state2.halt_until is None


class TestMWCBEdgeCases:
    """Edge cases: no opening price, reset, sequential levels."""

    def test_no_opening_price_returns_level_zero(self) -> None:
        """If no opening price set, return level=0 (no monitoring)."""
        monitor = MWCBMonitor()

        state = monitor.on_tick(18000.0, _ist(10, 0))

        assert state.level == 0
        assert state.is_halted is False
        assert state.halt_until is None
        assert state.decline_pct == 0.0

    def test_reset_clears_state(self) -> None:
        """reset() clears all state for new day."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        # Trigger L1
        monitor.on_tick(17900.0, _ist(10, 30))

        # Reset
        monitor.reset()

        # Should behave as if fresh — no opening price
        state = monitor.on_tick(17900.0, _ist(10, 30))
        assert state.level == 0
        assert state.is_halted is False

    def test_l2_after_1430_halts_remainder(self) -> None:
        """L2 after 14:30 halts for remainder of day."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        # Trigger L1 (no halt after 14:30)
        monitor.on_tick(17900.0, _ist(14, 35))

        # Trigger L2 after 14:30 -> remainder of day
        tick_time = _ist(14, 40)
        state = monitor.on_tick(16800.0, tick_time)

        assert state.level == 2
        assert state.is_halted is True
        assert state.halt_until == _ist(15, 30)

    def test_same_level_not_triggered_twice(self) -> None:
        """Each level triggers only ONCE per day."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        # Trigger L1
        state1 = monitor.on_tick(17900.0, _ist(10, 30))
        assert state1.level == 1
        assert state1.is_halted is True

        # Same decline again after halt expires — L1 should NOT re-trigger
        state2 = monitor.on_tick(17900.0, _ist(11, 45))
        assert state2.level == 1
        assert state2.is_halted is False  # halt expired, no re-trigger

    def test_price_recovery_does_not_downgrade_level(self) -> None:
        """Once L1 triggered, price recovery does not reset level to 0."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        # Trigger L1
        monitor.on_tick(17900.0, _ist(10, 30))

        # Price recovers above 10% threshold after halt expires
        state = monitor.on_tick(19500.0, _ist(11, 45))

        # Level stays at 1 (highest triggered), not downgraded
        assert state.level == 1
        assert state.is_halted is False

    def test_l1_before_1300_then_l2_before_1300(self) -> None:
        """L1 before 13:00 (45+15 halt), then L2 before 13:00 (1h45m+15 halt)."""
        monitor = MWCBMonitor()
        monitor.set_opening_price(20000.0)

        # Trigger L1 at 10:00
        state1 = monitor.on_tick(17900.0, _ist(10, 0))
        assert state1.level == 1
        assert state1.halt_until == _ist(11, 0)  # 10:00 + 60min

        # L2 at 11:30 (after L1 halt expired, still before 13:00)
        state2 = monitor.on_tick(16800.0, _ist(11, 30))
        assert state2.level == 2
        assert state2.is_halted is True
        # 1h45m + 15min = 2h before 13:00
        assert state2.halt_until == _ist(13, 30)  # 11:30 + 120min

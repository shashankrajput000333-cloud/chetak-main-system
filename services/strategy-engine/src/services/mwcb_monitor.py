"""MWCB (Market-Wide Circuit Breaker) Monitor -- SEBI 3-level rules.

Monitors Nifty 50 index price against the opening price and triggers
circuit breaker halts per SEBI regulations.

Wiring: Constructed in engine.py, called in tick_evaluation.py before strategy
evaluation. reset() called in daily_orchestrator._pre_market().
set_opening_price() called in daily_orchestrator._market_open().
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from chetak_config_common.logging import get_logger

logger = get_logger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

_L1_THRESHOLD = -10.0
_L2_THRESHOLD = -15.0
_L3_THRESHOLD = -20.0

_MARKET_CLOSE_HOUR = 15
_MARKET_CLOSE_MINUTE = 30

_BOUNDARY_1300 = 13 * 60
_BOUNDARY_1430 = 14 * 60 + 30


@dataclass(frozen=True, slots=True)
class MWCBState:
    """Immutable snapshot of the current MWCB state."""

    level: int
    is_halted: bool
    halt_until: datetime | None
    decline_pct: float


def _minutes_from_midnight(ts: datetime) -> int:
    """Convert a datetime time-of-day to minutes from midnight."""
    return ts.hour * 60 + ts.minute


def _market_close_on(ts: datetime) -> datetime:
    """Return 15:30 IST on the same date as ts."""
    return ts.replace(
        hour=_MARKET_CLOSE_HOUR,
        minute=_MARKET_CLOSE_MINUTE,
        second=0,
        microsecond=0,
    )


def _halt_duration_l1(tod: int) -> timedelta | None:
    """L1: before 13:00 -> 60m, 13:00-14:30 -> 30m, after 14:30 -> None."""
    if tod < _BOUNDARY_1300:
        return timedelta(minutes=60)
    if tod < _BOUNDARY_1430:
        return timedelta(minutes=30)
    return None


def _halt_duration_l2(tod: int, tick_time: datetime) -> timedelta | None:
    """L2: before 13:00 -> 120m, 13:00-14:30 -> 60m, after 14:30 -> remainder."""
    if tod < _BOUNDARY_1300:
        return timedelta(minutes=120)
    if tod < _BOUNDARY_1430:
        return timedelta(minutes=60)
    close = _market_close_on(tick_time)
    return close - tick_time


class MWCBMonitor:
    """Monitors Nifty 50 for SEBI Market-Wide Circuit Breaker triggers."""

    def __init__(self) -> None:
        self._opening_price: float | None = None
        self._triggered_levels: set[int] = set()
        self._highest_level: int = 0
        self._current_halt_until: datetime | None = None

    def set_opening_price(self, nifty_open: float) -> None:
        """Record Nifty 50 opening price for the trading day."""
        self._opening_price = nifty_open
        logger.info("MWCB opening price set: %.2f", nifty_open)

    def on_tick(self, nifty_price: float, timestamp: datetime) -> MWCBState:
        """Evaluate a Nifty 50 tick against MWCB thresholds."""
        if self._opening_price is None:
            return MWCBState(level=0, is_halted=False, halt_until=None, decline_pct=0.0)

        decline_pct = ((nifty_price - self._opening_price) / self._opening_price) * 100.0

        if self._current_halt_until is not None and timestamp >= self._current_halt_until:
            self._current_halt_until = None

        if self._current_halt_until is not None:
            return MWCBState(
                level=self._highest_level,
                is_halted=True,
                halt_until=self._current_halt_until,
                decline_pct=decline_pct,
            )

        tod = _minutes_from_midnight(timestamp)

        if decline_pct <= _L3_THRESHOLD and 3 not in self._triggered_levels and self._can_trigger(3):
            self._trigger_level(3, timestamp, tod)
        elif decline_pct <= _L2_THRESHOLD and 2 not in self._triggered_levels and self._can_trigger(2):
            self._trigger_level(2, timestamp, tod)
        elif decline_pct <= _L1_THRESHOLD and 1 not in self._triggered_levels and self._can_trigger(1):
            self._trigger_level(1, timestamp, tod)

        return MWCBState(
            level=self._highest_level,
            is_halted=self._current_halt_until is not None,
            halt_until=self._current_halt_until,
            decline_pct=decline_pct,
        )

    def reset(self) -> None:
        """Clear all state for a new trading day."""
        self._opening_price = None
        self._triggered_levels.clear()
        self._highest_level = 0
        self._current_halt_until = None
        logger.info("MWCB monitor reset for new day")

    def _can_trigger(self, level: int) -> bool:
        """Levels must trigger sequentially: L1 before L2 before L3."""
        if level == 1:
            return True
        return (level - 1) in self._triggered_levels

    def _trigger_level(self, level: int, timestamp: datetime, tod_minutes: int) -> None:
        """Activate a circuit breaker level and compute halt duration."""
        self._triggered_levels.add(level)
        self._highest_level = max(self._highest_level, level)

        halt_duration: timedelta | None = None

        if level == 1:
            halt_duration = _halt_duration_l1(tod_minutes)
        elif level == 2:
            halt_duration = _halt_duration_l2(tod_minutes, timestamp)
        elif level == 3:
            close = _market_close_on(timestamp)
            halt_duration = close - timestamp

        if halt_duration is not None:
            self._current_halt_until = timestamp + halt_duration
            logger.warning(
                "MWCB Level %d triggered at %s -- halt until %s",
                level,
                timestamp.strftime("%H:%M:%S"),
                self._current_halt_until.strftime("%H:%M:%S"),
            )
        else:
            logger.info(
                "MWCB Level %d triggered at %s -- no halt (time-of-day rule)",
                level,
                timestamp.strftime("%H:%M:%S"),
            )

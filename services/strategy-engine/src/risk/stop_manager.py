"""Centralized Stop-Loss / Trailing Stop Manager.

Provides unified stop management across all strategies:
  * Fixed stop-loss (absolute price level)
  * Trailing stop (ATR-based or percentage-based)
  * Time-based stop (max holding period)
  * Chandelier exit (ATR-based trailing from highest high)

Integrates with PositionManager to auto-generate exit signals when
stops are hit.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from enum import Enum

from ..models import NormalizedTick, OrderSide, Signal, SignalType

logger = logging.getLogger(__name__)


class StopType(str, Enum):
    FIXED = "fixed"
    TRAILING_PCT = "trailing_pct"
    TRAILING_ATR = "trailing_atr"
    TIME_BASED = "time_based"
    CHANDELIER = "chandelier"


@dataclass(slots=True)
class StopOrder:
    """A stop order attached to a position."""
    strategy_id: str
    symbol: str
    side: str  # position side (BUY or SELL)
    stop_type: StopType
    # Fixed stop
    stop_price: float = 0.0
    # Trailing
    trail_pct: float = 0.0
    trail_atr_mult: float = 2.0
    highest_price: float = 0.0
    lowest_price: float = float("inf")
    # Time-based
    entry_time: float = 0.0
    max_hold_seconds: float = 0.0
    # Computed
    current_stop: float = 0.0


class StopManager:
    """Centralized stop-loss management for all strategies.

    Usage::

        mgr = StopManager()
        mgr.add_stop(StopOrder(...))
        signal = mgr.check(tick, atr=2.5)
    """

    def __init__(self) -> None:
        self._stops: dict[tuple[str, str], list[StopOrder]] = {}  # (sid, symbol) -> stops

    def add_stop(self, stop: StopOrder) -> None:
        """Add a stop order for a position."""
        key = (stop.strategy_id, stop.symbol)
        self._stops.setdefault(key, []).append(stop)
        logger.debug(
            "Stop added: %s %s type=%s price=%.2f",
            stop.strategy_id, stop.symbol, stop.stop_type.value, stop.stop_price,
        )

    def remove_stops(self, strategy_id: str, symbol: str) -> None:
        """Remove all stops for a position."""
        self._stops.pop((strategy_id, symbol), None)

    def remove_all_for_strategy(self, strategy_id: str) -> None:
        """Remove all stops for a strategy."""
        keys_to_remove = [k for k in self._stops if k[0] == strategy_id]
        for key in keys_to_remove:
            del self._stops[key]

    def check(
        self, tick: NormalizedTick, strategy_id: str, atr: float = 0.0,
    ) -> Signal | None:
        """Check all stops for a position against current tick.

        Returns an exit Signal if any stop is triggered, None otherwise.
        """
        key = (strategy_id, tick.symbol)
        stops = self._stops.get(key)
        if not stops:
            return None

        for stop in stops:
            triggered = self._evaluate_stop(stop, tick, atr)
            if triggered:
                # Remove all stops for this position
                self._stops.pop(key, None)
                # Generate exit signal
                exit_type = SignalType.SELL if stop.side == "BUY" else SignalType.BUY
                return Signal(
                    strategy_id=strategy_id,
                    symbol=tick.symbol,
                    signal_type=exit_type,
                    price=tick.price,
                    confidence=1.0,
                    metadata={
                        "stop_type": stop.stop_type.value,
                        "stop_price": stop.current_stop,
                        "trigger_price": tick.price,
                    },
                )

        return None

    def _evaluate_stop(
        self, stop: StopOrder, tick: NormalizedTick, atr: float,
    ) -> bool:
        """Evaluate a single stop. Returns True if triggered."""
        price = tick.price

        if stop.stop_type == StopType.FIXED:
            return self._check_fixed(stop, price)

        elif stop.stop_type == StopType.TRAILING_PCT:
            return self._check_trailing_pct(stop, price)

        elif stop.stop_type == StopType.TRAILING_ATR:
            return self._check_trailing_atr(stop, price, atr)

        elif stop.stop_type == StopType.TIME_BASED:
            return self._check_time(stop)

        elif stop.stop_type == StopType.CHANDELIER:
            return self._check_chandelier(stop, price, atr)

        return False

    @staticmethod
    def _check_fixed(stop: StopOrder, price: float) -> bool:
        if stop.side == "BUY":
            return price <= stop.stop_price
        return price >= stop.stop_price

    @staticmethod
    def _check_trailing_pct(stop: StopOrder, price: float) -> bool:
        if stop.side == "BUY":
            stop.highest_price = max(stop.highest_price, price)
            stop.current_stop = stop.highest_price * (1 - stop.trail_pct / 100)
            return price <= stop.current_stop
        else:
            stop.lowest_price = min(stop.lowest_price, price)
            stop.current_stop = stop.lowest_price * (1 + stop.trail_pct / 100)
            return price >= stop.current_stop

    @staticmethod
    def _check_trailing_atr(
        stop: StopOrder, price: float, atr: float,
    ) -> bool:
        if atr <= 0:
            return False
        if stop.side == "BUY":
            stop.highest_price = max(stop.highest_price, price)
            stop.current_stop = stop.highest_price - (atr * stop.trail_atr_mult)
            return price <= stop.current_stop
        else:
            stop.lowest_price = min(stop.lowest_price, price)
            stop.current_stop = stop.lowest_price + (atr * stop.trail_atr_mult)
            return price >= stop.current_stop

    @staticmethod
    def _check_time(stop: StopOrder) -> bool:
        if stop.max_hold_seconds <= 0:
            return False
        elapsed = time.monotonic() - stop.entry_time
        return elapsed >= stop.max_hold_seconds

    @staticmethod
    def _check_chandelier(
        stop: StopOrder, price: float, atr: float,
    ) -> bool:
        """Chandelier exit: trail from highest high by N*ATR."""
        if atr <= 0:
            return False
        if stop.side == "BUY":
            stop.highest_price = max(stop.highest_price, price)
            stop.current_stop = stop.highest_price - (atr * stop.trail_atr_mult)
            return price <= stop.current_stop
        else:
            stop.lowest_price = min(stop.lowest_price, price)
            stop.current_stop = stop.lowest_price + (atr * stop.trail_atr_mult)
            return price >= stop.current_stop

    def get_active_stops(self, strategy_id: str | None = None) -> list[StopOrder]:
        """Get all active stop orders, optionally filtered by strategy."""
        result: list[StopOrder] = []
        for key, stops in self._stops.items():
            if strategy_id and key[0] != strategy_id:
                continue
            result.extend(stops)
        return result

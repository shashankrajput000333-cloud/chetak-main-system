"""TrailingStopManager -- dynamic trailing stop adjustment per position.

Supports two modes:
  * **Percentage-based**: trail by N% below the peak price
  * **ATR-based**: trail by N * ATR below the peak price

The trailing stop never moves downward for longs (upward for shorts).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from ..models import NormalizedTick, OrderSide, Position, Signal, SignalType

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class StopConfig:
    """Configuration for trailing stop."""

    trail_pct: float = 1.5       # percentage trail
    atr_multiplier: float = 0.0  # if > 0, use ATR-based trail
    initial_stop_pct: float = 2.0  # initial stop loss percentage


class TrailingStopManager:
    """Manage trailing stops for all positions in a strategy.

    Usage::

        tsm = TrailingStopManager(StopConfig(trail_pct=1.5))
        exit_signal = tsm.update(position, tick, atr=25.0)
        if exit_signal:
            # position should be closed
    """

    def __init__(self, config: StopConfig | None = None) -> None:
        self._config = config or StopConfig()

    def initialize_stop(self, position: Position) -> None:
        """Set initial stop loss based on entry price."""
        if position.current_qty == 0:
            return
        pct = self._config.initial_stop_pct / 100.0
        entry = float(position.avg_entry_price)
        if position.side == OrderSide.BUY:
            position.trailing_stop = entry * (1 - pct)
        else:
            position.trailing_stop = entry * (1 + pct)

    def update(
        self,
        position: Position,
        tick: NormalizedTick,
        atr: float = 0.0,
    ) -> Signal | None:
        """Update trailing stop for a position.

        Returns an exit ``Signal`` if the stop is hit, otherwise ``None``.
        """
        if position.current_qty == 0:
            return None

        price = tick.price

        # Calculate trail distance
        if self._config.atr_multiplier > 0 and atr > 0:
            trail_distance = self._config.atr_multiplier * atr
        else:
            trail_distance = price * (self._config.trail_pct / 100.0)

        if position.side == OrderSide.BUY:
            # Long: stop moves up, never down
            new_stop = price - trail_distance
            if new_stop > position.trailing_stop:
                position.trailing_stop = new_stop

            # Check if stop hit
            if price <= position.trailing_stop:
                logger.info(
                    "Trailing stop hit (LONG): %s price=%.2f stop=%.2f",
                    tick.symbol,
                    price,
                    position.trailing_stop,
                )
                return Signal(
                    strategy_id=position.strategy_id,
                    symbol=tick.symbol,
                    signal_type=SignalType.SELL,
                    price=price,
                    confidence=1.0,
                    metadata={"reason": "trailing_stop", "stop_level": position.trailing_stop},
                )
        else:
            # Short: stop moves down, never up
            new_stop = price + trail_distance
            if new_stop < position.trailing_stop or position.trailing_stop == 0:
                position.trailing_stop = new_stop

            if price >= position.trailing_stop:
                logger.info(
                    "Trailing stop hit (SHORT): %s price=%.2f stop=%.2f",
                    tick.symbol,
                    price,
                    position.trailing_stop,
                )
                return Signal(
                    strategy_id=position.strategy_id,
                    symbol=tick.symbol,
                    signal_type=SignalType.BUY,
                    price=price,
                    confidence=1.0,
                    metadata={"reason": "trailing_stop", "stop_level": position.trailing_stop},
                )

        return None

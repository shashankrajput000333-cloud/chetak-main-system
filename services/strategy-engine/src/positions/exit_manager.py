"""ExitManager -- unified exit logic for target, time, and stop exits.

Manages three exit types per position:
1. **Target exit**: close when price reaches profit target
2. **Time-based exit**: close after max hold duration
3. **Trailing stop**: delegated to TrailingStopManager (existing)

All exit signals are routed through ``BaseStrategy.on_exit_signal()`` so
strategies can customise exit order creation.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from ..models import NormalizedTick, OrderSide, Position, Signal, SignalType

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ExitConfig:
    """Per-strategy exit configuration."""

    # Target exit (percentage from entry)
    target_pct: float = 2.0  # close at 2% profit
    enable_target: bool = True

    # Time-based exit (max hold in seconds)
    max_hold_seconds: int = 0  # 0 = disabled
    enable_time_exit: bool = False

    # Partial exit at target (0.0 = full, 0.5 = half)
    partial_exit_ratio: float = 0.0


class ExitManager:
    """Evaluate target and time-based exits for positions.

    Usage::

        em = ExitManager(ExitConfig(target_pct=1.5, max_hold_seconds=3600))
        signal = em.check_exits(position, tick)
        if signal:
            # position should be closed / partially closed
    """

    def __init__(self, config: ExitConfig | None = None) -> None:
        self._config = config or ExitConfig()
        # Track when positions were opened (strategy_id:symbol -> epoch_sec)
        self._entry_times: dict[str, float] = {}

    def on_position_open(self, position: Position) -> None:
        """Record position open time for time-based exit."""
        key = f"{position.strategy_id}:{position.symbol}"
        self._entry_times[key] = time.time()

    def on_position_close(self, position: Position) -> None:
        """Clean up entry time tracking."""
        key = f"{position.strategy_id}:{position.symbol}"
        self._entry_times.pop(key, None)

    def check_exits(self, position: Position, tick: NormalizedTick) -> Signal | None:
        """Check all exit conditions for a position.

        Returns an exit Signal if any condition is met, else None.
        Priority: Target > Time > (trailing stop handled separately).
        """
        if position.current_qty == 0:
            return None

        # ── Target exit ───────────────────────────────────────────────
        if self._config.enable_target and self._config.target_pct > 0:
            signal = self._check_target(position, tick)
            if signal:
                return signal

        # ── Time-based exit ───────────────────────────────────────────
        if self._config.enable_time_exit and self._config.max_hold_seconds > 0:
            signal = self._check_time(position, tick)
            if signal:
                return signal

        return None

    def _check_target(self, position: Position, tick: NormalizedTick) -> Signal | None:
        """Check if profit target is reached."""
        entry = float(position.avg_entry_price)
        if entry <= 0:
            return None

        target_pct = self._config.target_pct / 100.0
        price = tick.price

        if position.side == OrderSide.BUY:
            target_price = entry * (1 + target_pct)
            if price >= target_price:
                logger.info(
                    "Target exit (LONG): %s price=%.2f target=%.2f (%.1f%%)",
                    tick.symbol, price, target_price, self._config.target_pct,
                )
                return Signal(
                    strategy_id=position.strategy_id,
                    symbol=tick.symbol,
                    signal_type=SignalType.SELL,
                    price=price,
                    confidence=1.0,
                    metadata={"reason": "target_exit", "target_price": target_price},
                )
        else:
            target_price = entry * (1 - target_pct)
            if price <= target_price:
                logger.info(
                    "Target exit (SHORT): %s price=%.2f target=%.2f (%.1f%%)",
                    tick.symbol, price, target_price, self._config.target_pct,
                )
                return Signal(
                    strategy_id=position.strategy_id,
                    symbol=tick.symbol,
                    signal_type=SignalType.BUY,
                    price=price,
                    confidence=1.0,
                    metadata={"reason": "target_exit", "target_price": target_price},
                )

        return None

    def _check_time(self, position: Position, tick: NormalizedTick) -> Signal | None:
        """Check if max hold duration exceeded."""
        key = f"{position.strategy_id}:{position.symbol}"
        entry_time = self._entry_times.get(key)
        if entry_time is None:
            return None

        elapsed = time.time() - entry_time
        if elapsed < self._config.max_hold_seconds:
            return None

        exit_side = SignalType.SELL if position.side == OrderSide.BUY else SignalType.BUY
        logger.info(
            "Time exit: %s held %.0fs > max %ds",
            tick.symbol, elapsed, self._config.max_hold_seconds,
        )
        return Signal(
            strategy_id=position.strategy_id,
            symbol=tick.symbol,
            signal_type=exit_side,
            price=tick.price,
            confidence=1.0,
            metadata={"reason": "time_exit", "held_seconds": int(elapsed)},
        )

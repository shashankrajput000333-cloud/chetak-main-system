"""EMA Crossover Strategy -- trend-following with configurable periods.

Entry: Fast EMA crosses above slow EMA -> BUY
Exit:  Fast EMA crosses below slow EMA -> SELL

Parameters (via ``StrategyConfig.params``):
  * ``fast_period``: Fast EMA period (default 9)
  * ``slow_period``: Slow EMA period (default 21)
  * ``min_signal_interval_ms``: Minimum time between signals (default 300_000 = 5 min)
"""

from __future__ import annotations

from ..models import NormalizedTick, Signal, SignalType, StrategyConfig
from ..signal_pipeline.indicator_engine import IndicatorEngine
from .base import BaseStrategy


class EMACrossoverStrategy(BaseStrategy):
    """EMA crossover with configurable fast/slow periods."""

    name = "ema_crossover"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._fast_period: int = 9
        self._slow_period: int = 21
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._prev_fast_above: dict[str, bool | None] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._fast_period = config.params.get("fast_period", 9)
        self._slow_period = config.params.get("slow_period", 21)
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        # Use shared indicators from engine if available, else compute locally
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        fast_key = f"ema_{self._fast_period}"
        slow_key = f"ema_{self._slow_period}"
        fast_ema = indicators.get(fast_key)
        slow_ema = indicators.get(slow_key)

        if fast_ema is None or slow_ema is None:
            return None

        fast_above = fast_ema > slow_ema
        prev = self._prev_fast_above.get(tick.symbol)
        self._prev_fast_above[tick.symbol] = fast_above

        if prev is None:
            return None  # need previous state for crossover

        # Check signal interval
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        # Crossover detection
        if fast_above and not prev:
            # Bullish crossover
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=self.config.strategy_id if self.config else "",
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=0.7,
                metadata={"fast_ema": fast_ema, "slow_ema": slow_ema},
            )

        if not fast_above and prev:
            # Bearish crossover
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=self.config.strategy_id if self.config else "",
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=0.7,
                metadata={"fast_ema": fast_ema, "slow_ema": slow_ema},
            )

        return None

    def on_stop(self) -> None:
        self._prev_fast_above.clear()
        self._last_signal_at.clear()

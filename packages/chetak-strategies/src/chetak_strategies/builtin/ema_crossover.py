"""EMA Crossover Strategy -- trend-following with configurable periods.

Entry: Fast EMA crosses above slow EMA -> BUY
Exit:  Fast EMA crosses below slow EMA -> SELL
"""

from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType
from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("ema_crossover")
class EMACrossoverStrategy(BaseStrategy):
    """EMA crossover with configurable fast/slow periods."""

    name = "ema_crossover"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.4,
        MarketRegime.HIGH_VOL_RANGE: 0.6,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._fast_period: int = 9
        self._slow_period: int = 21
        self._orig_fast_period: int = 9
        self._orig_slow_period: int = 21
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._prev_fast_above: dict[str, bool | None] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._fast_period = config.params.get("fast_period", 9)
        self._slow_period = config.params.get("slow_period", 21)
        self._orig_fast_period = self._fast_period
        self._orig_slow_period = self._slow_period
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        fast_key = f"ema_{self._fast_period}_ratio"
        slow_key = f"ema_{self._slow_period}_ratio"
        fast_val = indicators.get(fast_key)
        slow_val = indicators.get(slow_key)

        if fast_val is None or slow_val is None:
            return None

        fast_above = fast_val > slow_val
        prev = self._prev_fast_above.get(tick.symbol)
        self._prev_fast_above[tick.symbol] = fast_above

        if prev is None:
            return None

        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""

        if fast_above and not prev:
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid, symbol=tick.symbol,
                signal_type=SignalType.BUY, price=tick.price,
                confidence=0.7,
                metadata={"fast_ema": fast_val, "slow_ema": slow_val},
            )
        if not fast_above and prev:
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid, symbol=tick.symbol,
                signal_type=SignalType.SELL, price=tick.price,
                confidence=0.7,
                metadata={"fast_ema": fast_val, "slow_ema": slow_val},
            )
        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust EMA periods based on market regime.

        TRENDING_UP/TRENDING_DOWN: Shorten periods (x0.7) to react faster.
        LOW_VOL_RANGE: Lengthen periods (x1.3) to filter noise.
        Other regimes: Restore original periods.
        """
        # Always reset to originals before applying new multiplier
        fast = self._orig_fast_period
        slow = self._orig_slow_period

        if regime in (MarketRegime.TRENDING_UP, MarketRegime.TRENDING_DOWN):
            fast = max(2, int(fast * 0.7))
            slow = max(3, int(slow * 0.7))
        elif regime == MarketRegime.LOW_VOL_RANGE:
            fast = int(fast * 1.3)
            slow = int(slow * 1.3)

        self._fast_period = fast
        self._slow_period = slow

    def on_stop(self) -> None:
        self._prev_fast_above.clear()
        self._last_signal_at.clear()

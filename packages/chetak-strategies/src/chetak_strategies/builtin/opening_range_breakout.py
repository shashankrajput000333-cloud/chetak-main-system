"""Opening Range Breakout (ORB) Strategy -- intraday breakout on opening range.

Phase 1 (first N minutes): Track high/low of the opening range per symbol.
Phase 2 (after range set): BUY above range_high, SELL below range_low.

Filters: volume_ratio > threshold, ADX > min_adx, range width within bounds.
Max 1 trade per symbol per day.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("opening_range_breakout")
class OpeningRangeBreakoutStrategy(BaseStrategy):
    """Breakout strategy based on the opening range of the trading session."""

    name = "opening_range_breakout"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.TRENDING_UP: 1.2,
        MarketRegime.TRENDING_DOWN: 1.2,
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._disabled: bool = False

        # Config params
        self._range_minutes: int = 15
        self._min_range_pct: float = 0.2
        self._max_range_pct: float = 1.5
        self._volume_threshold: float = 1.5
        self._target_multiple: float = 2.0
        self._min_adx: float = 20.0

        # Per-symbol state
        self._range_high: dict[str, float] = {}
        self._range_low: dict[str, float] = {}
        self._range_set: dict[str, bool] = {}
        self._range_start_ts: dict[str, int] = {}
        self._traded_today: dict[str, bool] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._range_minutes = config.params.get("range_minutes", 15)
        self._min_range_pct = config.params.get("min_range_pct", 0.2)
        self._max_range_pct = config.params.get("max_range_pct", 1.5)
        self._volume_threshold = config.params.get("volume_threshold", 1.5)
        self._target_multiple = config.params.get("target_multiple", 2.0)
        self._min_adx = config.params.get("min_adx", 20.0)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:  # noqa: C901
        if getattr(self, "_disabled", False):
            return None

        sym = tick.symbol

        # Phase 1: Build the opening range
        if not self._range_set.get(sym, False):
            if sym not in self._range_start_ts:
                self._range_start_ts[sym] = tick.timestamp
                self._range_high[sym] = tick.price
                self._range_low[sym] = tick.price
                return None

            # Update range bounds
            if tick.price > self._range_high[sym]:
                self._range_high[sym] = tick.price
            if tick.price < self._range_low[sym]:
                self._range_low[sym] = tick.price

            # Check if range period elapsed
            elapsed_ms = tick.timestamp - self._range_start_ts[sym]
            if elapsed_ms >= self._range_minutes * 60 * 1000:
                self._range_set[sym] = True
            return None

        # Phase 2: Breakout detection
        if self._traded_today.get(sym, False):
            return None

        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        vol_ratio = indicators.get("volume_ratio")
        adx = indicators.get("adx_14")

        if vol_ratio is None or adx is None:
            return None

        # Volume filter
        if vol_ratio < self._volume_threshold:
            return None

        # ADX filter
        if adx < self._min_adx:
            return None

        range_high = self._range_high[sym]
        range_low = self._range_low[sym]
        range_width = range_high - range_low

        if range_width <= 0:
            return None

        # Range width percentage filter
        range_pct = (range_width / range_low) * 100.0
        if range_pct < self._min_range_pct or range_pct > self._max_range_pct:
            return None

        sid = self.config.strategy_id if self.config else ""

        # BUY: price breaks above range_high
        if tick.price > range_high:
            excess = tick.price - range_high
            confidence = min(1.0, 0.5 + excess / range_width * 0.5)
            self._traded_today[sym] = True
            return Signal(
                strategy_id=sid,
                symbol=sym,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "range_high": range_high,
                    "range_low": range_low,
                    "stop": range_low,
                    "target": tick.price + range_width * self._target_multiple,
                },
            )

        # SELL: price breaks below range_low
        if tick.price < range_low:
            excess = range_low - tick.price
            confidence = min(1.0, 0.5 + excess / range_width * 0.5)
            self._traded_today[sym] = True
            return Signal(
                strategy_id=sid,
                symbol=sym,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "range_high": range_high,
                    "range_low": range_low,
                    "stop": range_high,
                    "target": tick.price - range_width * self._target_multiple,
                },
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Disable in CRISIS regime."""
        self._disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._range_high.clear()
        self._range_low.clear()
        self._range_set.clear()
        self._range_start_ts.clear()
        self._traded_today.clear()

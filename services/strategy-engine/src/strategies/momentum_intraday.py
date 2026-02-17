"""Momentum Intraday Strategy -- opening range breakout with volume confirmation.

Entry: Price breaks above/below opening range with volume spike -> BUY/SELL
Exit: Trailing stop or EOD exit at 15:15 IST

Parameters:
  * ``opening_range_minutes``: Minutes to define opening range (default 15)
  * ``volume_multiplier``: Volume must be N times avg (default 1.5)
  * ``momentum_threshold_pct``: Min price move % to trigger (default 1.5)
  * ``trailing_stop_pct``: Trailing stop percentage (default 1.5)
  * ``eod_exit_hour``: Hour (IST) to force exit (default 15)
  * ``eod_exit_minute``: Minute to force exit (default 15)
"""

from __future__ import annotations

from ..models import NormalizedTick, Signal, SignalType, StrategyConfig
from ..signal_pipeline.indicator_engine import IndicatorEngine
from .base import BaseStrategy


class MomentumIntradayStrategy(BaseStrategy):
    """Intraday momentum with opening range breakout."""

    name = "momentum_intraday"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._opening_range: dict[str, tuple[float, float]] = {}  # symbol -> (high, low)
        self._range_set: dict[str, bool] = {}
        self._entry_triggered: dict[str, bool] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._opening_range_min = config.params.get("opening_range_minutes", 15)
        self._volume_mult = config.params.get("volume_multiplier", 1.5)
        self._momentum_pct = config.params.get("momentum_threshold_pct", 1.5)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        symbol = tick.symbol
        sid = self.config.strategy_id if self.config else ""

        # Build opening range for first N minutes of trading day
        # (simplified: uses first 15 ticks' high/low as proxy)
        if not self._range_set.get(symbol, False):
            rng = self._opening_range.get(symbol)
            if rng is None:
                self._opening_range[symbol] = (tick.price, tick.price)
            else:
                self._opening_range[symbol] = (
                    max(rng[0], tick.price),
                    min(rng[1], tick.price),
                )
            # After accumulating enough ticks, lock the range
            count = self._indicator_engine._states.get(symbol)
            if count and count.tick_count >= self._opening_range_min * 10:
                self._range_set[symbol] = True
            return None

        rng = self._opening_range.get(symbol, (0, 0))
        range_high, range_low = rng
        if range_high <= range_low:
            return None

        # Check volume confirmation
        vol_ratio = indicators.get("volume_ratio", 0.0) if indicators else 0.0
        if vol_ratio < self._volume_mult:
            return None

        # Already triggered today?
        if self._entry_triggered.get(symbol, False):
            return None

        # Breakout above opening range high
        breakout_pct = (tick.price - range_high) / range_high * 100
        if breakout_pct >= self._momentum_pct:
            self._entry_triggered[symbol] = True
            return Signal(
                strategy_id=sid,
                symbol=symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=min(1.0, breakout_pct / 3.0),
                metadata={
                    "range_high": range_high,
                    "range_low": range_low,
                    "breakout_pct": breakout_pct,
                    "volume_ratio": vol_ratio,
                },
            )

        # Breakdown below opening range low
        breakdown_pct = (range_low - tick.price) / range_low * 100
        if breakdown_pct >= self._momentum_pct:
            self._entry_triggered[symbol] = True
            return Signal(
                strategy_id=sid,
                symbol=symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=min(1.0, breakdown_pct / 3.0),
                metadata={
                    "range_high": range_high,
                    "range_low": range_low,
                    "breakdown_pct": breakdown_pct,
                    "volume_ratio": vol_ratio,
                },
            )

        return None

    def on_stop(self) -> None:
        self._opening_range.clear()
        self._range_set.clear()
        self._entry_triggered.clear()

"""Momentum Intraday Strategy -- opening range breakout with volume confirmation."""

from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("momentum_intraday")
class MomentumIntradayStrategy(BaseStrategy):
    """Intraday momentum with opening range breakout."""

    name = "momentum_intraday"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.2,
        MarketRegime.HIGH_VOL_RANGE: 0.6,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._opening_range: dict[str, tuple[float, float]] = {}
        self._range_set: dict[str, bool] = {}
        self._entry_triggered: dict[str, bool] = {}
        self._opening_range_min: int = 15
        self._volume_mult: float = 1.5
        self._momentum_pct: float = 1.5
        self._confidence_boost: float = 1.0

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._opening_range_min = config.params.get("opening_range_minutes", 15)
        self._volume_mult = config.params.get("volume_multiplier", 1.5)
        self._momentum_pct = config.params.get("momentum_threshold_pct", 1.5)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        symbol = tick.symbol
        sid = self.config.strategy_id if self.config else ""

        if not self._range_set.get(symbol, False):
            rng = self._opening_range.get(symbol)
            if rng is None:
                self._opening_range[symbol] = (tick.price, tick.price)
            else:
                self._opening_range[symbol] = (max(rng[0], tick.price), min(rng[1], tick.price))
            state = self._indicator_engine._states.get(symbol)
            if state and state.tick_count >= self._opening_range_min * 10:
                self._range_set[symbol] = True
            return None

        rng = self._opening_range.get(symbol, (0, 0))
        range_high, range_low = rng
        if range_high <= range_low:
            return None

        vol_ratio = indicators.get("volume_ratio", 0.0) if indicators else 0.0
        if vol_ratio < self._volume_mult:
            return None

        if self._entry_triggered.get(symbol, False):
            return None

        breakout_pct = (tick.price - range_high) / range_high * 100
        if breakout_pct >= self._momentum_pct:
            self._entry_triggered[symbol] = True
            sig = Signal(
                strategy_id=sid, symbol=symbol, signal_type=SignalType.BUY,
                price=tick.price,
                confidence=min(1.0, breakout_pct / 3.0) * self._confidence_boost,
            )
            return self._apply_sector_adjustment(sig)

        breakdown_pct = (range_low - tick.price) / range_low * 100
        if breakdown_pct >= self._momentum_pct:
            self._entry_triggered[symbol] = True
            sig = Signal(
                strategy_id=sid, symbol=symbol, signal_type=SignalType.SELL,
                price=tick.price,
                confidence=min(1.0, breakdown_pct / 3.0) * self._confidence_boost,
            )
            return self._apply_sector_adjustment(sig)

        return None

    def _apply_sector_adjustment(self, signal: Signal) -> Signal:
        """Reduce confidence by 15% in lagging/weakening sectors."""
        sector_phase = getattr(self, "_current_sector_phase", None)
        if sector_phase in ("lagging", "weakening"):
            signal.confidence = max(0.0, min(1.0, signal.confidence * 0.85))
        return signal

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Boost confidence in trending regimes with high Hurst exponent.

        TRENDING_UP + H > 0.6 → price persistence is strong, boost confidence.
        All other conditions → neutral (1.0 multiplier).
        Signal.confidence clamps to [0, 1] automatically.
        """
        if regime == MarketRegime.TRENDING_UP and hurst > 0.6:
            self._confidence_boost = 1.2
        else:
            self._confidence_boost = 1.0

    def on_stop(self) -> None:
        self._opening_range.clear()
        self._range_set.clear()
        self._entry_triggered.clear()
        self._confidence_boost = 1.0

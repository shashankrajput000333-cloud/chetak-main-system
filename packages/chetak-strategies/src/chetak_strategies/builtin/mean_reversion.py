"""Mean Reversion Strategy -- Bollinger Band extremes with RSI confirmation."""

from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("mean_reversion")
class MeanReversionStrategy(BaseStrategy):
    """Mean reversion at Bollinger Band extremes."""

    name = "mean_reversion"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.2,
        MarketRegime.HIGH_VOL_RANGE: 0.6,
        MarketRegime.TRENDING_UP: 0.3,
        MarketRegime.TRENDING_DOWN: 0.3,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._rsi_oversold: float = 30.0
        self._rsi_overbought: float = 70.0
        self._crisis_disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._rsi_oversold = config.params.get("rsi_oversold", 30.0)
        self._rsi_overbought = config.params.get("rsi_overbought", 70.0)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if self._crisis_disabled:
            return None

        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        sid = self.config.strategy_id if self.config else ""
        price = tick.price

        # Compute Bollinger position: (price - lower) / (upper - lower) → 0..1
        bb_upper = indicators.get("bb_upper")
        bb_lower = indicators.get("bb_lower")
        rsi = indicators.get("rsi_14")

        if bb_upper is None or bb_lower is None or rsi is None:
            return None

        bb_width = bb_upper - bb_lower
        bb_pos = (price - bb_lower) / bb_width if bb_width > 0 else 0.5

        if bb_pos <= 0.0 and rsi < self._rsi_oversold:
            return Signal(
                strategy_id=sid, symbol=tick.symbol,
                signal_type=SignalType.BUY, price=price,
                confidence=min(1.0, (self._rsi_oversold - rsi) / self._rsi_oversold),
            )

        if bb_pos >= 1.0 and rsi > self._rsi_overbought:
            return Signal(
                strategy_id=sid, symbol=tick.symbol,
                signal_type=SignalType.SELL, price=price,
                confidence=min(1.0, (rsi - self._rsi_overbought) / (100 - self._rsi_overbought)),
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Disable signal generation during CRISIS regime.

        Mean reversion is dangerous in crisis conditions where prices trend
        sharply away from the mean. All other regimes allow normal operation.
        """
        self._crisis_disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._crisis_disabled = False

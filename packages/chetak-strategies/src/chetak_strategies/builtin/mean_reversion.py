"""Mean Reversion Strategy -- Bollinger Band extremes with RSI confirmation."""

from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.registry import register_strategy


@register_strategy("mean_reversion")
class MeanReversionStrategy(BaseStrategy):
    """Mean reversion at Bollinger Band extremes."""

    name = "mean_reversion"
    version = "1.0.0"

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._rsi_oversold: float = 30.0
        self._rsi_overbought: float = 70.0

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._rsi_oversold = config.params.get("rsi_oversold", 30.0)
        self._rsi_overbought = config.params.get("rsi_overbought", 70.0)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        sid = self.config.strategy_id if self.config else ""
        price = tick.price
        bb_pos = indicators.get("bb_position")
        rsi = indicators.get("rsi_14")

        if bb_pos is None or rsi is None:
            return None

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

    def on_stop(self) -> None:
        pass

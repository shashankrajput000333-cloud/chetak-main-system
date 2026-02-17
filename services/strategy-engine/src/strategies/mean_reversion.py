"""Mean Reversion Strategy -- Bollinger Band extremes with RSI confirmation.

Entry: Price touches lower BB + RSI < 30 -> BUY
       Price touches upper BB + RSI > 70 -> SELL
Exit:  Price returns to BB middle band or trailing stop

Parameters:
  * ``bb_period``: Bollinger Band period (default 20)
  * ``bb_std``: Standard deviations (default 2.0)
  * ``rsi_oversold``: RSI oversold threshold (default 30)
  * ``rsi_overbought``: RSI overbought threshold (default 70)
"""

from __future__ import annotations

from ..models import NormalizedTick, Signal, SignalType, StrategyConfig
from ..signal_pipeline.indicator_engine import IndicatorEngine
from .base import BaseStrategy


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

        bb_lower = indicators.get("bb_lower")
        bb_upper = indicators.get("bb_upper")
        rsi = indicators.get("rsi_14")

        if bb_lower is None or bb_upper is None or rsi is None:
            return None

        # Oversold: price at/below lower BB + RSI oversold
        if price <= bb_lower and rsi < self._rsi_oversold:
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=price,
                confidence=min(1.0, (self._rsi_oversold - rsi) / self._rsi_oversold),
                metadata={"bb_lower": bb_lower, "rsi": rsi, "reason": "oversold"},
            )

        # Overbought: price at/above upper BB + RSI overbought
        if price >= bb_upper and rsi > self._rsi_overbought:
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=price,
                confidence=min(1.0, (rsi - self._rsi_overbought) / (100 - self._rsi_overbought)),
                metadata={"bb_upper": bb_upper, "rsi": rsi, "reason": "overbought"},
            )

        return None

    def on_stop(self) -> None:
        pass

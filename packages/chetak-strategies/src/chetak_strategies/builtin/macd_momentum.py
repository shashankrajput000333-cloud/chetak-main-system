"""MACD Momentum Strategy -- crossover with volume confirmation.

Entry BUY:  MACD crosses above signal AND volume_ratio > threshold
Entry SELL: MACD crosses below signal
Confidence: proportional to MACD histogram magnitude.
"""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType
from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("macd_momentum")
class MACDMomentumStrategy(BaseStrategy):
    """MACD crossover with volume confirmation for momentum entries."""

    name = "macd_momentum"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._volume_threshold: float = 1.2
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._prev_macd_above: dict[str, bool | None] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._volume_threshold = config.params.get("volume_threshold", 1.2)
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        macd = indicators.get("macd")
        macd_signal = indicators.get("macd_signal")
        macd_histogram = indicators.get("macd_histogram")
        volume_ratio = indicators.get("volume_ratio")

        if macd is None or macd_signal is None or macd_histogram is None:
            return None

        macd_above = macd > macd_signal
        prev = self._prev_macd_above.get(tick.symbol)
        self._prev_macd_above[tick.symbol] = macd_above

        # Need previous state to detect crossover
        if prev is None:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""

        # BUY: MACD crosses above signal with volume confirmation
        if macd_above and not prev:
            vol = volume_ratio if volume_ratio is not None else 0.0
            if vol < self._volume_threshold:
                return None
            confidence = min(1.0, abs(macd_histogram) * 10)
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "macd": macd,
                    "macd_signal": macd_signal,
                    "histogram": macd_histogram,
                    "volume_ratio": vol,
                },
            )

        # SELL: MACD crosses below signal (no volume requirement)
        if not macd_above and prev:
            confidence = min(1.0, abs(macd_histogram) * 10)
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "macd": macd,
                    "macd_signal": macd_signal,
                    "histogram": macd_histogram,
                },
            )

        return None

    def on_stop(self) -> None:
        self._prev_macd_above.clear()
        self._last_signal_at.clear()

"""Ascending Triangle Breakout -- chart pattern strategy with volume confirmation.

Entry BUY:  Ascending triangle detected + price breaks above resistance
            + volume_ratio > 1.5 + pattern confidence > 0.5
Stop loss:  Below the most recent rising support level
Take profit: Measured move target (resistance + pattern height)
Cooldown:   10-minute minimum between signals (pattern trades are slower)

The strategy feeds each completed 1-minute candle into a PatternDetector,
then checks for breakout conditions on every tick. A breakout is confirmed
when the tick price exceeds resistance AND the current candle has above-
average volume.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.indicators.pattern_detector import (
    AscendingTrianglePattern,
    PatternDetector,
)
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@dataclass
class _CandleAccumulator:
    """Accumulates ticks into 1-minute candles for pattern detection."""

    high: float = 0.0
    low: float = float("inf")
    close: float = 0.0
    tick_count: int = 0
    candle_ticks: int = 15  # ticks per synthetic candle

    def update(self, price: float) -> bool:
        """Add a tick price. Returns True when candle completes."""
        if self.tick_count == 0:
            self.high = price
            self.low = price
        else:
            self.high = max(self.high, price)
            self.low = min(self.low, price)
        self.close = price
        self.tick_count += 1

        return self.tick_count >= self.candle_ticks

    def reset(self) -> None:
        """Reset for the next candle."""
        self.high = 0.0
        self.low = float("inf")
        self.close = 0.0
        self.tick_count = 0


@register_strategy("ascending_triangle")
class AscendingTriangleStrategy(BaseStrategy):
    """Ascending triangle breakout strategy with volume confirmation.

    Detects ascending triangle patterns (flat resistance + rising support)
    and trades the upside breakout when confirmed by volume surge.
    """

    name = "ascending_triangle"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.LOW_VOL_RANGE: 0.8,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_DOWN: 0.2,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._pattern_detector = PatternDetector()

        # Configuration (overridden in on_start from config.params)
        self._min_confidence: float = 0.5
        self._volume_threshold: float = 1.5
        self._cooldown_ms: int = 600_000  # 10 minutes
        self._candle_ticks: int = 15

        # Per-symbol state
        self._active_patterns: dict[str, AscendingTrianglePattern] = {}
        self._last_signal_at: dict[str, int] = {}
        self._candle_accumulators: dict[str, _CandleAccumulator] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        params = config.params

        self._min_confidence = params.get("min_confidence", 0.5)
        self._volume_threshold = params.get("volume_threshold", 1.5)
        self._cooldown_ms = params.get("cooldown_ms", 600_000)
        self._candle_ticks = params.get("candle_ticks", 15)

        # Pattern detector config
        swing_lookback = params.get("swing_lookback", 5)
        resistance_tol = params.get("resistance_tolerance_pct", 0.5)
        min_resistance = params.get("min_resistance_touches", 3)
        min_support = params.get("min_support_points", 2)
        self._pattern_detector = PatternDetector(
            swing_lookback=swing_lookback,
            resistance_tolerance_pct=resistance_tol,
            min_resistance_touches=min_resistance,
            min_support_points=min_support,
        )

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if self._disabled:
            return None

        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        symbol = tick.symbol

        # Accumulate ticks into candle buffer
        acc = self._get_accumulator(symbol)
        candle_complete = acc.update(tick.price)

        if candle_complete:
            # Feed completed candle into pattern detector
            self._pattern_detector.update(
                symbol, acc.high, acc.low, acc.close
            )
            # Re-detect pattern after each new candle
            pattern = self._pattern_detector.detect_ascending_triangle(symbol)
            if pattern is not None:
                self._active_patterns[symbol] = pattern
            acc.reset()

        # Check for breakout signal
        return self._check_breakout(tick, indicators, symbol)

    def _get_accumulator(self, symbol: str) -> _CandleAccumulator:
        """Get or create candle accumulator for a symbol."""
        if symbol not in self._candle_accumulators:
            self._candle_accumulators[symbol] = _CandleAccumulator(
                candle_ticks=self._candle_ticks,
            )
        return self._candle_accumulators[symbol]

    def _check_breakout(
        self,
        tick: NormalizedTick,
        indicators: dict[str, Any],
        symbol: str,
    ) -> Signal | None:
        """Check if current tick constitutes a breakout above resistance."""
        pattern = self._active_patterns.get(symbol)
        if pattern is None:
            return None

        # Confidence gate
        if pattern.confidence < self._min_confidence:
            return None

        # Price must be above resistance level
        if tick.price <= pattern.resistance_level:
            return None

        # Volume confirmation
        volume_ratio = indicators.get("volume_ratio")
        if volume_ratio is None or volume_ratio < self._volume_threshold:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(symbol, 0)
        if now - last < self._cooldown_ms:
            return None

        # ATR for stop/target sizing
        atr = indicators.get("atr_14")

        # Compute stop and target from pattern geometry
        stop_loss = pattern.support_levels[-1] if pattern.support_levels else (
            tick.price - (atr * 2.0 if atr else tick.price * 0.02)
        )
        target = pattern.breakout_target

        self._last_signal_at[symbol] = now

        # Invalidate the pattern after triggering (one shot per pattern)
        del self._active_patterns[symbol]

        sid = self.config.strategy_id if self.config else ""

        return Signal(
            strategy_id=sid,
            symbol=symbol,
            signal_type=SignalType.BUY,
            price=tick.price,
            confidence=pattern.confidence,
            metadata={
                "pattern": "ascending_triangle",
                "resistance": pattern.resistance_level,
                "touch_count": pattern.touch_count,
                "support_levels": list(pattern.support_levels),
                "stop": stop_loss,
                "target": target,
                "volume_ratio": volume_ratio,
                "trendline_slope": pattern.trendline_slope,
                "atr": atr,
            },
        )

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust strategy parameters based on market regime.

        CRISIS: Disable strategy entirely.
        HIGH_VOL_RANGE: Increase min confidence to 0.7, require more volume.
        TRENDING_DOWN: Increase min confidence to 0.65.
        TRENDING_UP / LOW_VOL_RANGE: Use config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_confidence = cfg.get("min_confidence", 0.5)
        default_volume = cfg.get("volume_threshold", 1.5)

        if regime == MarketRegime.HIGH_VOL_RANGE:
            self._min_confidence = max(default_confidence, 0.7)
            self._volume_threshold = default_volume * 1.3
        elif regime == MarketRegime.TRENDING_DOWN:
            self._min_confidence = max(default_confidence, 0.65)
            self._volume_threshold = default_volume
        else:
            self._min_confidence = default_confidence
            self._volume_threshold = default_volume

    def on_stop(self) -> None:
        self._active_patterns.clear()
        self._last_signal_at.clear()
        self._candle_accumulators.clear()
        self._pattern_detector.reset()

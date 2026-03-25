"""Bollinger Breakout Strategy -- trend-following on volatility expansion.

Entry: Price breaks ABOVE upper BB with volume confirmation -> BUY
       Price breaks BELOW lower BB with volume confirmation -> SELL
Exit:  Opposite signal or position manager stop/target.

Opposite of mean_reversion.py which fades BB extremes.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("bollinger_breakout")
class BollingerBreakoutStrategy(BaseStrategy):
    """Breakout strategy buying upper-band breaks and selling lower-band breaks."""

    name = "bollinger_breakout"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.7,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 0.8,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._volume_mult: float = 1.2
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._volume_mult = config.params.get("volume_multiplier", 1.2)
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        bb_upper = indicators.get("bb_upper")
        bb_lower = indicators.get("bb_lower")
        bb_middle = indicators.get("bb_middle")
        vol_ratio = indicators.get("volume_ratio")

        if bb_upper is None or bb_lower is None or bb_middle is None:
            return None
        if vol_ratio is None:
            return None

        # Volume filter: require above-average volume for breakout confirmation
        if vol_ratio < self._volume_mult:
            return None

        # Cooldown
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""
        band_width = bb_upper - bb_lower
        if band_width <= 0:
            return None

        # BUY: price breaks above upper band
        if tick.price > bb_upper:
            excess = tick.price - bb_upper
            confidence = min(1.0, 0.5 + excess / band_width)
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={"bb_upper": bb_upper, "volume_ratio": vol_ratio},
            )

        # SELL: price breaks below lower band
        if tick.price < bb_lower:
            excess = bb_lower - tick.price
            confidence = min(1.0, 0.5 + excess / band_width)
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={"bb_lower": bb_lower, "volume_ratio": vol_ratio},
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust volume confirmation threshold based on market regime.

        CRISIS: Disable strategy entirely.
        LOW_VOL_RANGE: Require 1.5x default volume for higher confirmation.
        TRENDING_UP/DOWN: Use default volume requirement.
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_vol = cfg.get("volume_multiplier", 1.2)

        if regime == MarketRegime.LOW_VOL_RANGE:
            self._volume_mult = default_vol * 1.5
        else:
            self._volume_mult = default_vol

    def on_stop(self) -> None:
        self._last_signal_at.clear()

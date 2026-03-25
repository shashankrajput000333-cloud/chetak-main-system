"""VWAP Mean Reversion Strategy -- buy/sell at VWAP +/- std deviation extremes.

Entry BUY:  price < VWAP - multiplier * band_width  (oversold)
Entry SELL: price > VWAP + multiplier * band_width  (overbought)
Confidence: proportional to distance from VWAP.
Cooldown:   configurable minimum interval between signals per symbol.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("vwap_reversion")
class VWAPReversionStrategy(BaseStrategy):
    """VWAP mean reversion using Bollinger Band width as volatility proxy."""

    name = "vwap_reversion"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.2,
        MarketRegime.HIGH_VOL_RANGE: 0.8,
        MarketRegime.TRENDING_UP: 0.3,
        MarketRegime.TRENDING_DOWN: 0.3,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._vwap_std_multiplier: float = 2.0
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._vwap_std_multiplier = config.params.get("vwap_std_multiplier", 2.0)
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        vwap = indicators.get("vwap")
        bb_upper = indicators.get("bb_upper")
        bb_lower = indicators.get("bb_lower")
        bb_middle = indicators.get("bb_middle")

        if vwap is None or bb_upper is None or bb_lower is None or bb_middle is None:
            return None

        # Use half Bollinger Band width as std deviation proxy
        band_width = (bb_upper - bb_lower) / 2.0
        if band_width <= 0:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""
        deviation = (tick.price - vwap) / band_width if band_width > 0 else 0.0

        # BUY: price is significantly below VWAP (oversold)
        if deviation < -self._vwap_std_multiplier:
            confidence = min(1.0, abs(deviation) / (self._vwap_std_multiplier * 2))
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "vwap": vwap,
                    "deviation": deviation,
                    "band_width": band_width,
                },
            )

        # SELL: price is significantly above VWAP (overbought)
        if deviation > self._vwap_std_multiplier:
            confidence = min(1.0, abs(deviation) / (self._vwap_std_multiplier * 2))
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "vwap": vwap,
                    "deviation": deviation,
                    "band_width": band_width,
                },
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust VWAP deviation multiplier based on market regime.

        CRISIS: Disable strategy entirely.
        LOW_VOL_RANGE: Reduce multiplier (tighter bands, more signals).
        TRENDING_UP/DOWN: Increase multiplier (wider bands, fewer false reversions).
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_mult = cfg.get("vwap_std_multiplier", 2.0)

        if regime == MarketRegime.LOW_VOL_RANGE:
            self._vwap_std_multiplier = default_mult * 0.75
        elif regime in (MarketRegime.TRENDING_UP, MarketRegime.TRENDING_DOWN):
            self._vwap_std_multiplier = default_mult * 1.5
        else:
            self._vwap_std_multiplier = default_mult

    def on_stop(self) -> None:
        self._last_signal_at.clear()

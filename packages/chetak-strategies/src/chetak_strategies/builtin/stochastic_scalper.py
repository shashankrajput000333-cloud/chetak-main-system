"""Stochastic RSI Scalper -- oversold/overbought with dual confirmation.

Entry BUY:  Stochastic %K < oversold threshold AND RSI < rsi_oversold
Entry SELL: Stochastic %K > overbought threshold AND RSI > rsi_overbought
Confidence: proportional to how extreme the readings are.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("stochastic_scalper")
class StochasticScalperStrategy(BaseStrategy):
    """Stochastic + RSI dual-confirmation scalper."""

    name = "stochastic_scalper"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.2,
        MarketRegime.HIGH_VOL_RANGE: 0.7,
        MarketRegime.TRENDING_UP: 0.4,
        MarketRegime.TRENDING_DOWN: 0.4,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._stoch_oversold: float = 20.0
        self._stoch_overbought: float = 80.0
        self._rsi_oversold: float = 35.0
        self._rsi_overbought: float = 65.0
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._oversold: float = 20.0
        self._overbought: float = 80.0
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._stoch_oversold = config.params.get("stoch_oversold", 20.0)
        self._stoch_overbought = config.params.get("stoch_overbought", 80.0)
        self._oversold = self._stoch_oversold
        self._overbought = self._stoch_overbought
        self._rsi_oversold = config.params.get("rsi_oversold", 35.0)
        self._rsi_overbought = config.params.get("rsi_overbought", 65.0)
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        stoch_k = indicators.get("stoch_k")
        rsi = indicators.get("rsi_14")

        if stoch_k is None or rsi is None:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""

        # BUY: oversold on both stochastic and RSI
        if stoch_k < self._stoch_oversold and rsi < self._rsi_oversold:
            # Confidence: how far into oversold territory
            stoch_conf = (self._stoch_oversold - stoch_k) / self._stoch_oversold
            rsi_conf = (self._rsi_oversold - rsi) / self._rsi_oversold
            confidence = min(1.0, (stoch_conf + rsi_conf) / 2.0)
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "stoch_k": stoch_k,
                    "rsi_14": rsi,
                },
            )

        # SELL: overbought on both stochastic and RSI
        if stoch_k > self._stoch_overbought and rsi > self._rsi_overbought:
            # Confidence: how far into overbought territory
            stoch_range = 100.0 - self._stoch_overbought
            rsi_range = 100.0 - self._rsi_overbought
            stoch_conf = (stoch_k - self._stoch_overbought) / stoch_range if stoch_range > 0 else 0.5
            rsi_conf = (rsi - self._rsi_overbought) / rsi_range if rsi_range > 0 else 0.5
            confidence = min(1.0, (stoch_conf + rsi_conf) / 2.0)
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "stoch_k": stoch_k,
                    "rsi_14": rsi,
                },
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust stochastic bands based on market regime.

        CRISIS: Disable strategy entirely.
        LOW_VOL_RANGE: Tighten bands (15/85) for higher quality signals.
        TRENDING_UP/DOWN: Widen bands (25/75) to reduce false signals.
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        if regime == MarketRegime.LOW_VOL_RANGE:
            self._oversold = 15.0
            self._overbought = 85.0
            self._stoch_oversold = 15.0
            self._stoch_overbought = 85.0
        elif regime in (MarketRegime.TRENDING_UP, MarketRegime.TRENDING_DOWN):
            self._oversold = 25.0
            self._overbought = 75.0
            self._stoch_oversold = 25.0
            self._stoch_overbought = 75.0
        else:
            default_os = cfg.get("stoch_oversold", 20.0)
            default_ob = cfg.get("stoch_overbought", 80.0)
            self._oversold = default_os
            self._overbought = default_ob
            self._stoch_oversold = default_os
            self._stoch_overbought = default_ob

    def on_stop(self) -> None:
        self._last_signal_at.clear()

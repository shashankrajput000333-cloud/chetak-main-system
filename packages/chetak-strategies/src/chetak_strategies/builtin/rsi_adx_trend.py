"""RSI-ADX Trend Strategy -- trend confirmation with pullback entry.

Entry: ADX > 25 (strong trend) + price > EMA + RSI 35-50 -> BUY (pullback in uptrend)
       ADX > 25 (strong trend) + price < EMA + RSI 50-65 -> SELL (bounce in downtrend)

Combines ADX for trend strength with RSI for optimal entry timing.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("rsi_adx_trend")
class RSIADXTrendStrategy(BaseStrategy):
    """Trend-following with ADX confirmation and RSI pullback entry."""

    name = "rsi_adx_trend"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.6,
        MarketRegime.HIGH_VOL_RANGE: 0.7,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._adx_threshold: float = 25.0
        self._ema_period: int = 21
        self._rsi_buy_low: float = 35.0
        self._rsi_buy_high: float = 50.0
        self._rsi_sell_low: float = 50.0
        self._rsi_sell_high: float = 65.0
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._adx_threshold = config.params.get("adx_threshold", 25.0)
        self._ema_period = config.params.get("ema_period", 21)
        self._rsi_buy_low = config.params.get("rsi_buy_low", 35.0)
        self._rsi_buy_high = config.params.get("rsi_buy_high", 50.0)
        self._rsi_sell_low = config.params.get("rsi_sell_low", 50.0)
        self._rsi_sell_high = config.params.get("rsi_sell_high", 65.0)
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        adx = indicators.get("adx_14")
        rsi = indicators.get("rsi_14")
        ema = indicators.get(f"ema_{self._ema_period}")

        if adx is None or rsi is None or ema is None:
            return None

        # Trend filter: ADX must be above threshold
        if adx < self._adx_threshold:
            return None

        # Cooldown
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""

        # ADX score: how far above threshold (normalized 0-1)
        adx_score = min(1.0, (adx - self._adx_threshold) / 25.0)

        # Uptrend pullback: price > EMA and RSI in buy zone
        if tick.price > ema and self._rsi_buy_low <= rsi <= self._rsi_buy_high:
            rsi_range = self._rsi_buy_high - self._rsi_buy_low
            rsi_mid = self._rsi_buy_low + rsi_range / 2
            rsi_score = 1.0 - abs(rsi - rsi_mid) / (rsi_range / 2) if rsi_range > 0 else 0.5
            confidence = 0.4 + 0.3 * adx_score + 0.3 * rsi_score
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={"adx": adx, "rsi": rsi, "ema": ema},
            )

        # Downtrend bounce: price < EMA and RSI in sell zone
        if tick.price < ema and self._rsi_sell_low <= rsi <= self._rsi_sell_high:
            rsi_range = self._rsi_sell_high - self._rsi_sell_low
            rsi_mid = self._rsi_sell_low + rsi_range / 2
            rsi_score = 1.0 - abs(rsi - rsi_mid) / (rsi_range / 2) if rsi_range > 0 else 0.5
            confidence = 0.4 + 0.3 * adx_score + 0.3 * rsi_score
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={"adx": adx, "rsi": rsi, "ema": ema},
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust ADX threshold based on market regime.

        CRISIS: Disable strategy entirely.
        LOW_VOL_RANGE: Lower ADX threshold to 20 (more sensitive trend detection).
        TRENDING_UP/DOWN: Use default threshold of 25.
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_adx = cfg.get("adx_threshold", 25.0)

        if regime == MarketRegime.LOW_VOL_RANGE:
            self._adx_threshold = 20.0
        else:
            self._adx_threshold = default_adx

    def on_stop(self) -> None:
        self._last_signal_at.clear()

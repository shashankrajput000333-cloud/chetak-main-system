"""VWAP Momentum Strategy -- follow institutional flow via VWAP crossovers.

Entry: Price crosses above VWAP with rising EMA -> BUY (institutional buying)
       Price crosses below VWAP with falling EMA -> SELL (institutional selling)

Opposite of vwap_reversion.py which fades moves away from VWAP.
"""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType
from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("vwap_momentum")
class VWAPMomentumStrategy(BaseStrategy):
    """Momentum strategy following VWAP crossovers with EMA trend confirmation."""

    name = "vwap_momentum"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.2,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._ema_period: int = 9
        self._min_interval_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._prev_above_vwap: dict[str, bool | None] = {}
        self._prev_ema: dict[str, float | None] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._ema_period = config.params.get("ema_period", 9)
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        vwap = indicators.get("vwap")
        ema = indicators.get(f"ema_{self._ema_period}")

        if vwap is None or ema is None:
            return None

        above_vwap = tick.price > vwap
        prev_above = self._prev_above_vwap.get(tick.symbol)
        prev_ema_val = self._prev_ema.get(tick.symbol)

        # Update state for next tick
        self._prev_above_vwap[tick.symbol] = above_vwap
        self._prev_ema[tick.symbol] = ema

        # Need previous state for crossover detection
        if prev_above is None or prev_ema_val is None:
            return None

        # Cooldown
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""

        # Cross above VWAP + EMA rising = BUY
        if above_vwap and not prev_above and ema > prev_ema_val:
            distance_pct = abs(tick.price - vwap) / vwap if vwap > 0 else 0
            confidence = min(1.0, 0.6 + distance_pct * 10.0)
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={"vwap": vwap, "ema": ema},
            )

        # Cross below VWAP + EMA falling = SELL
        if not above_vwap and prev_above and ema <= prev_ema_val:
            distance_pct = abs(tick.price - vwap) / vwap if vwap > 0 else 0
            confidence = min(1.0, 0.6 + distance_pct * 10.0)
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={"vwap": vwap, "ema": ema},
            )

        return None

    def on_stop(self) -> None:
        self._last_signal_at.clear()
        self._prev_above_vwap.clear()
        self._prev_ema.clear()

"""OBV Divergence Strategy -- detects institutional accumulation/distribution.

Bullish divergence BUY: OBV makes new high while price does NOT (accumulation).
Bearish divergence SELL: OBV makes new low while price does NOT (distribution).

Requires EMA crossover confirmation and RSI filter to avoid false signals.
"""
from __future__ import annotations

from collections import deque
from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("obv_divergence")
class OBVDivergenceStrategy(BaseStrategy):
    """Detects price-OBV divergence for institutional flow signals."""

    name = "obv_divergence"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.7,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 0.8,
        MarketRegime.TRENDING_DOWN: 0.8,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._lookback: int = 20
        self._rsi_max_buy: float = 65.0
        self._rsi_min_sell: float = 35.0
        self._cooldown_ms: int = 300_000
        self._last_signal_at: dict[str, int] = {}
        self._price_buf: dict[str, deque[float]] = {}
        self._obv_buf: dict[str, deque[float]] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._lookback = config.params.get("lookback", 20)
        self._rsi_max_buy = config.params.get("rsi_max_buy", 65.0)
        self._rsi_min_sell = config.params.get("rsi_min_sell", 35.0)
        self._cooldown_ms = config.params.get("cooldown_ms", 300_000)

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        sym = tick.symbol
        obv = indicators.get("obv")
        ema_9 = indicators.get("ema_9")
        ema_21 = indicators.get("ema_21")
        rsi = indicators.get("rsi_14")
        atr = indicators.get("atr_14")

        if obv is None or ema_9 is None or ema_21 is None or rsi is None or atr is None:
            return None

        # Maintain rolling buffers
        if sym not in self._price_buf:
            self._price_buf[sym] = deque(maxlen=self._lookback)
            self._obv_buf[sym] = deque(maxlen=self._lookback)

        price_buf = self._price_buf[sym]
        obv_buf = self._obv_buf[sym]
        price_buf.append(tick.price)
        obv_buf.append(obv)

        if len(price_buf) < self._lookback:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(sym, 0)
        if now - last < self._cooldown_ms:
            return None

        sid = self.config.strategy_id if self.config else ""
        price_max = max(price_buf)
        price_min = min(price_buf)
        obv_max = max(obv_buf)
        obv_min = min(obv_buf)

        # BULLISH DIVERGENCE: OBV new high, price NOT new high
        if (
            obv >= obv_max
            and tick.price < price_max * 0.99
            and ema_9 > ema_21
            and rsi < self._rsi_max_buy
        ):
            confidence = min(1.0, 0.5 + (obv - obv_max * 0.95) / (obv_max * 0.1 + 1))
            self._last_signal_at[sym] = now
            return Signal(
                strategy_id=sid,
                symbol=sym,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "divergence": "bullish",
                    "stop": tick.price - 1.5 * atr,
                    "target": tick.price + 2.5 * atr,
                },
            )

        # BEARISH DIVERGENCE: OBV new low, price NOT new low
        if (
            obv <= obv_min
            and tick.price > price_min * 1.01
            and ema_9 < ema_21
            and rsi > self._rsi_min_sell
        ):
            confidence = min(1.0, 0.5 + (obv_min * 0.95 - obv) / (abs(obv_min) * 0.1 + 1))
            self._last_signal_at[sym] = now
            return Signal(
                strategy_id=sid,
                symbol=sym,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=confidence,
                metadata={
                    "divergence": "bearish",
                    "stop": tick.price + 1.5 * atr,
                    "target": tick.price - 2.5 * atr,
                },
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Disable in CRISIS; restore defaults otherwise."""
        self._disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._last_signal_at.clear()
        self._price_buf.clear()
        self._obv_buf.clear()

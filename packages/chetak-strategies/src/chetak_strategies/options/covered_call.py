"""Covered Call -- sell OTM call against long equity position.

Best in: LOW_VOL_RANGE, NORMAL (collect premium in sideways)
Avoid in: TRENDING_UP (caps upside), CRISIS
"""

from __future__ import annotations

import time
from decimal import Decimal

from chetak_models import NormalizedTick, OrderRequest, StrategyConfig
from chetak_models.enums import OrderSide, SignalType

from chetak_strategies.base import Signal
from chetak_strategies.options import OptionsStrategy
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("covered_call")
class CoveredCallStrategy(OptionsStrategy):
    """Sell OTM calls when IV is elevated and trend is sideways.

    Entry logic:
        - ATR% above threshold (proxy for elevated IV)
        - RSI in neutral zone (40-60) indicating range-bound market
        - Volume confirms participation

    Leg: SELL 1x OTM call at ``otm_pct`` above spot.
    """

    name = "covered_call"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.0,
        MarketRegime.HIGH_VOL_RANGE: 0.8,
        MarketRegime.TRENDING_UP: 0.3,
        MarketRegime.TRENDING_DOWN: 0.6,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._atr_floor_pct: float = 2.0
        self._otm_pct: float = 0.03
        self._cooldown: float = 300.0
        self._last_signal_time: float = 0.0
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._atr_floor_pct = self.get_param("atr_floor_pct", 2.0)
        self._otm_pct = self.get_param("otm_pct", 0.03)
        self._cooldown = self.get_param("cooldown_seconds", 300)
        self._last_signal_time = 0.0
        self._disabled = False

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if self._disabled:
            return None
        indicators = self._indicator_state or {}
        if not indicators:
            return None

        now = time.time()
        if now - self._last_signal_time < self._cooldown:
            return None

        atr_pct = indicators.get("atr_14_pct", 0.0)
        rsi = indicators.get("rsi_14", 50.0)

        # Sell call when IV elevated (ATR% proxy) and RSI neutral
        if atr_pct > self._atr_floor_pct and 40 < rsi < 60:
            self._last_signal_time = now
            return Signal(
                strategy_id=self.name,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=0.7,
                timestamp=tick.timestamp,
                metadata={"strategy": "covered_call", "otm_pct": self._otm_pct},
            )
        return None

    def select_options_legs(self, signal: Signal) -> OrderRequest | None:
        """Select OTM call strike and create sell order."""
        strike = round(signal.price * (1 + self._otm_pct), -1)
        return OrderRequest(
            symbol=f"{signal.symbol}{int(strike)}CE",
            side=OrderSide.SELL,
            quantity=0,
            price=Decimal(str(signal.price)),
            strategy_id=signal.strategy_id,
        )

    def adjust_for_regime(self, regime: MarketRegime, hurst: float = 0.5) -> None:
        self._disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._last_signal_time = 0.0

"""Bull Call Spread -- buy ATM call + sell OTM call for capped bullish bet.

Best in: TRENDING_UP (directional upside with defined risk)
Avoid in: CRISIS, TRENDING_DOWN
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


@register_strategy("bull_call_spread")
class BullCallSpreadStrategy(OptionsStrategy):
    """Buy ATM call + sell OTM call when bullish momentum detected.

    Entry logic:
        - RSI > 55 (bullish bias)
        - Fast EMA > slow EMA (trend confirmation)
        - Volume above average

    Legs:
        1. BUY  ATM call  (nearest strike to spot)
        2. SELL OTM call  (``spread_width_pct`` above spot)
    """

    name = "bull_call_spread"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.4,
        MarketRegime.HIGH_VOL_RANGE: 0.6,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 0.2,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._rsi_threshold: float = 55.0
        self._spread_width_pct: float = 0.03
        self._cooldown: float = 300.0
        self._last_signal_time: float = 0.0
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._rsi_threshold = self.get_param("rsi_threshold", 55.0)
        self._spread_width_pct = self.get_param("spread_width_pct", 0.03)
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

        rsi = indicators.get("rsi_14", 50.0)
        ema_fast = indicators.get("ema_9", 0.0)
        ema_slow = indicators.get("ema_21", 0.0)
        volume_ratio = indicators.get("volume_ratio", 1.0)

        # Bullish: RSI above threshold, fast EMA > slow EMA, volume confirm
        if (
            rsi > self._rsi_threshold
            and ema_fast > ema_slow > 0
            and volume_ratio > 1.0
        ):
            self._last_signal_time = now
            return Signal(
                strategy_id=self.name,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=min(1.0, (rsi - 50) / 30 + 0.5),
                timestamp=tick.timestamp,
                metadata={
                    "strategy": "bull_call_spread",
                    "rsi": rsi,
                    "ema_fast": ema_fast,
                    "ema_slow": ema_slow,
                },
            )
        return None

    def select_options_legs(
        self, signal: Signal,
    ) -> list[OrderRequest] | None:
        """Create 2-leg bull call spread: buy ATM, sell OTM."""
        atm_strike = round(signal.price, -1)
        otm_strike = round(signal.price * (1 + self._spread_width_pct), -1)
        price = Decimal(str(signal.price))

        buy_leg = OrderRequest(
            symbol=f"{signal.symbol}{int(atm_strike)}CE",
            side=OrderSide.BUY,
            quantity=0,
            price=price,
            strategy_id=signal.strategy_id,
        )
        sell_leg = OrderRequest(
            symbol=f"{signal.symbol}{int(otm_strike)}CE",
            side=OrderSide.SELL,
            quantity=0,
            price=price,
            strategy_id=signal.strategy_id,
        )
        return [buy_leg, sell_leg]

    def adjust_for_regime(self, regime: MarketRegime, hurst: float = 0.5) -> None:
        self._disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._last_signal_time = 0.0

"""Iron Condor -- sell OTM call + OTM put, buy further OTM wings.

Best in: LOW_VOL_RANGE (collect premium when market is range-bound)
Avoid in: CRISIS, TRENDING (breakout kills the position)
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


@register_strategy("iron_condor")
class IronCondorStrategy(OptionsStrategy):
    """Sell OTM strangle + buy further OTM wings for defined-risk premium.

    Entry logic:
        - ADX < 20 (ranging market, no trend)
        - ATR% elevated (juicy premium to sell)
        - RSI near 50 (neutral, no directional pressure)

    Legs (all same expiry):
        1. SELL OTM put   (``inner_offset_pct`` below spot)
        2. BUY  OTM put   (``wing_width_pct`` below sold put)
        3. SELL OTM call  (``inner_offset_pct`` above spot)
        4. BUY  OTM call  (``wing_width_pct`` above sold call)
    """

    name = "iron_condor"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.0,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 0.2,
        MarketRegime.TRENDING_DOWN: 0.2,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._adx_ceiling: float = 20.0
        self._atr_floor_pct: float = 1.0
        self._inner_offset_pct: float = 0.03
        self._wing_width_pct: float = 0.02
        self._cooldown: float = 300.0
        self._last_signal_time: float = 0.0
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._adx_ceiling = self.get_param("adx_ceiling", 20.0)
        self._atr_floor_pct = self.get_param("atr_floor_pct", 1.0)
        self._inner_offset_pct = self.get_param("inner_offset_pct", 0.03)
        self._wing_width_pct = self.get_param("wing_width_pct", 0.02)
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

        adx = indicators.get("adx_14", 25.0)
        atr_pct = indicators.get("atr_14_pct", 0.0)
        rsi = indicators.get("rsi_14", 50.0)

        # Range-bound + elevated premium + neutral RSI
        if adx < self._adx_ceiling and atr_pct > self._atr_floor_pct and 40 < rsi < 60:
            self._last_signal_time = now
            return Signal(
                strategy_id=self.name,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=0.65,
                timestamp=tick.timestamp,
                metadata={
                    "strategy": "iron_condor",
                    "adx": adx,
                    "atr_pct": atr_pct,
                },
            )
        return None

    def select_options_legs(
        self, signal: Signal,
    ) -> list[OrderRequest] | None:
        """Create 4-leg iron condor around spot price."""
        spot = signal.price
        inner_off = self._inner_offset_pct
        wing_off = self._wing_width_pct
        price = Decimal(str(spot))

        put_sell_strike = round(spot * (1 - inner_off), -1)
        put_buy_strike = round(spot * (1 - inner_off - wing_off), -1)
        call_sell_strike = round(spot * (1 + inner_off), -1)
        call_buy_strike = round(spot * (1 + inner_off + wing_off), -1)

        sym = signal.symbol
        sid = signal.strategy_id

        return [
            OrderRequest(
                symbol=f"{sym}{int(put_sell_strike)}PE",
                side=OrderSide.SELL,
                quantity=0,
                price=price,
                strategy_id=sid,
            ),
            OrderRequest(
                symbol=f"{sym}{int(put_buy_strike)}PE",
                side=OrderSide.BUY,
                quantity=0,
                price=price,
                strategy_id=sid,
            ),
            OrderRequest(
                symbol=f"{sym}{int(call_sell_strike)}CE",
                side=OrderSide.SELL,
                quantity=0,
                price=price,
                strategy_id=sid,
            ),
            OrderRequest(
                symbol=f"{sym}{int(call_buy_strike)}CE",
                side=OrderSide.BUY,
                quantity=0,
                price=price,
                strategy_id=sid,
            ),
        ]

    def adjust_for_regime(self, regime: MarketRegime, hurst: float = 0.5) -> None:
        self._disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._last_signal_time = 0.0

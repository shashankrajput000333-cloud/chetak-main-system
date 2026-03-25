"""Long Straddle -- buy ATM call + ATM put to profit from big moves.

Best in: HIGH_VOL_RANGE (expect large directional move)
Avoid in: LOW_VOL_RANGE (premium decay kills position), CRISIS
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


@register_strategy("straddle")
class StraddleStrategy(OptionsStrategy):
    """Buy ATM call + ATM put when a large move is expected.

    Entry logic:
        - ADX rising (directional energy building)
        - Volume ratio elevated (institutional participation)
        - ATR% high enough to justify premium outlay

    Legs:
        1. BUY ATM call (nearest strike to spot)
        2. BUY ATM put  (same strike)
    """

    name = "straddle"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 0.2,
        MarketRegime.HIGH_VOL_RANGE: 1.0,
        MarketRegime.TRENDING_UP: 0.7,
        MarketRegime.TRENDING_DOWN: 0.7,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._adx_threshold: float = 20.0
        self._volume_ratio_min: float = 1.3
        self._atr_floor_pct: float = 1.0
        self._cooldown: float = 300.0
        self._last_signal_time: float = 0.0
        self._prev_adx: float = 0.0
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._adx_threshold = self.get_param("adx_threshold", 20.0)
        self._volume_ratio_min = self.get_param("volume_ratio_min", 1.3)
        self._atr_floor_pct = self.get_param("atr_floor_pct", 1.0)
        self._cooldown = self.get_param("cooldown_seconds", 300)
        self._last_signal_time = 0.0
        self._prev_adx = 0.0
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

        adx = indicators.get("adx_14", 0.0)
        volume_ratio = indicators.get("volume_ratio", 1.0)
        atr_pct = indicators.get("atr_14_pct", 0.0)

        adx_rising = adx > self._prev_adx
        self._prev_adx = adx

        # Big move expected: ADX rising above threshold + volume + ATR
        if (
            adx > self._adx_threshold
            and adx_rising
            and volume_ratio > self._volume_ratio_min
            and atr_pct > self._atr_floor_pct
        ):
            self._last_signal_time = now
            return Signal(
                strategy_id=self.name,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=min(1.0, adx / 40),
                timestamp=tick.timestamp,
                metadata={
                    "strategy": "straddle",
                    "adx": adx,
                    "volume_ratio": volume_ratio,
                },
            )
        return None

    def select_options_legs(
        self, signal: Signal,
    ) -> list[OrderRequest] | None:
        """Create 2-leg ATM straddle: buy call + buy put at same strike."""
        atm_strike = round(signal.price, -1)
        price = Decimal(str(signal.price))
        sym = signal.symbol
        sid = signal.strategy_id

        return [
            OrderRequest(
                symbol=f"{sym}{int(atm_strike)}CE",
                side=OrderSide.BUY,
                quantity=0,
                price=price,
                strategy_id=sid,
            ),
            OrderRequest(
                symbol=f"{sym}{int(atm_strike)}PE",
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
        self._prev_adx = 0.0

"""Pivot Bounce Strategy -- trades bounces off standard pivot support/resistance.

Computes classic pivot levels from previous day OHLC:
    P  = (H + L + C) / 3
    R1 = 2P - L,  R2 = P + (H - L)
    S1 = 2P - H,  S2 = P - (H - L)

BUY at S1/S2 when price within tolerance, RSI < threshold, stoch_k < stoch_d.
SELL at R1/R2 when price within tolerance, RSI > threshold, stoch_k > stoch_d.
S2/R2 signals receive higher confidence (0.7) than S1/R1 (0.6).
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("pivot_bounce")
class PivotBounceStrategy(BaseStrategy):
    """Trades bounces off standard pivot support and resistance levels."""

    name = "pivot_bounce"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.2,
        MarketRegime.HIGH_VOL_RANGE: 0.8,
        MarketRegime.TRENDING_UP: 0.4,
        MarketRegime.TRENDING_DOWN: 0.4,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._disabled: bool = False

        # Config params
        self._tolerance_pct: float = 0.1
        self._min_rsi_support: float = 40.0
        self._max_rsi_resist: float = 60.0
        self._cooldown_ms: int = 600_000

        # Per-symbol state
        self._pivots: dict[str, dict[str, float]] = {}
        self._prev_price: dict[str, float] = {}
        self._last_signal_at: dict[str, int] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._tolerance_pct = config.params.get("tolerance_pct", 0.1)
        self._min_rsi_support = config.params.get("min_rsi_support", 40.0)
        self._max_rsi_resist = config.params.get("max_rsi_resist", 60.0)
        self._cooldown_ms = config.params.get("cooldown_ms", 600_000)

    def _compute_pivots(self, symbol: str) -> dict[str, float] | None:
        """Compute standard pivot levels from daily OHLC. Returns None if unavailable."""
        daily = getattr(self, "_daily_ohlc", None)
        if daily is None:
            return None

        h = daily.high
        l = daily.low  # noqa: E741
        c = daily.close

        p = (h + l + c) / 3.0
        return {
            "P": p,
            "R1": 2.0 * p - l,
            "R2": p + (h - l),
            "S1": 2.0 * p - h,
            "S2": p - (h - l),
        }

    def _near_level(self, price: float, level: float) -> bool:
        """Check if price is within tolerance_pct of a pivot level."""
        if level == 0.0:
            return False
        return abs(price - level) / level * 100.0 <= self._tolerance_pct

    def on_tick(self, tick: NormalizedTick) -> Signal | None:  # noqa: C901
        if getattr(self, "_disabled", False):
            return None

        sym = tick.symbol

        # Ensure pivots are computed for this symbol
        if sym not in self._pivots:
            pivots = self._compute_pivots(sym)
            if pivots is None:
                return None
            self._pivots[sym] = pivots

        pivots = self._pivots[sym]

        # Get indicators
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            self._prev_price[sym] = tick.price
            return None

        rsi = indicators.get("rsi_14")
        stoch_k = indicators.get("stoch_k")
        stoch_d = indicators.get("stoch_d")

        if rsi is None or stoch_k is None or stoch_d is None:
            self._prev_price[sym] = tick.price
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(sym, 0)
        if now - last < self._cooldown_ms:
            self._prev_price[sym] = tick.price
            return None

        sid = self.config.strategy_id if self.config else ""
        price = tick.price
        pivot_p = pivots["P"]

        # --- BUY: check S2 first (stronger level), then S1 ---
        if rsi < self._min_rsi_support and stoch_k < stoch_d:
            for level_name, confidence in [("S2", 0.7), ("S1", 0.6)]:
                level_val = pivots[level_name]
                if self._near_level(price, level_val):
                    stop = level_val * (1.0 - 0.3 / 100.0)
                    self._last_signal_at[sym] = now
                    self._prev_price[sym] = price
                    return Signal(
                        strategy_id=sid,
                        symbol=sym,
                        signal_type=SignalType.BUY,
                        price=price,
                        confidence=confidence,
                        timestamp=now,
                        metadata={
                            "level": level_name,
                            "pivot_value": level_val,
                            "stop": stop,
                            "target": pivot_p,
                        },
                    )

        # --- SELL: check R2 first (stronger level), then R1 ---
        if rsi > self._max_rsi_resist and stoch_k > stoch_d:
            for level_name, confidence in [("R2", 0.7), ("R1", 0.6)]:
                level_val = pivots[level_name]
                if self._near_level(price, level_val):
                    stop = level_val * (1.0 + 0.3 / 100.0)
                    self._last_signal_at[sym] = now
                    self._prev_price[sym] = price
                    return Signal(
                        strategy_id=sid,
                        symbol=sym,
                        signal_type=SignalType.SELL,
                        price=price,
                        confidence=confidence,
                        timestamp=now,
                        metadata={
                            "level": level_name,
                            "pivot_value": level_val,
                            "stop": stop,
                            "target": pivot_p,
                        },
                    )

        self._prev_price[sym] = price
        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Disable in CRISIS regime."""
        self._disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._pivots.clear()
        self._prev_price.clear()
        self._last_signal_at.clear()

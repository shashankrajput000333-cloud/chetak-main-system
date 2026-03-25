"""Fibonacci Retracement Strategy -- buy pullbacks to key Fibonacci levels.

Entry BUY:  Price touches the 61.8% retracement level from above in an uptrend
            (ADX > 20, EMA_9 > EMA_21), then ticks back above it.
Exit:       Take profit at fib_swing_high (previous swing high),
            stop loss at fib_786 (78.6% retracement).

Q-Logic layer -- zero infra imports.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("fibonacci_retracement")
class FibonacciRetracementStrategy(BaseStrategy):
    """Buy pullbacks to Fibonacci 61.8% retracement in confirmed uptrends.

    Entry logic:
      1. Uptrend filter: ADX > 20 AND EMA_9 > EMA_21
      2. Price recently dipped to or below fib_618 (touch detection)
      3. Price then recovers back above fib_618 (bounce confirmation)
      4. Higher confidence when price also respected fib_500

    Exit targets (communicated via signal metadata):
      - Take profit: fib_swing_high (previous swing high)
      - Stop loss:   fib_786 (78.6% retracement level)
    """

    name = "fibonacci_retracement"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.TRENDING_UP: 1.2,
        MarketRegime.TRENDING_DOWN: 0.3,
        MarketRegime.LOW_VOL_RANGE: 0.4,
        MarketRegime.HIGH_VOL_RANGE: 0.6,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        # Configurable parameters (overridden by on_start)
        self._adx_threshold: float = 20.0
        self._min_interval_ms: int = 300_000  # 5-minute cooldown
        # Retracement level key to trigger entry (default: 61.8%)
        self._entry_fib_key: str = "fib_618"
        # Per-symbol state
        self._near_fib_618: dict[str, bool] = {}
        self._last_signal_time: dict[str, int] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._adx_threshold = config.params.get("adx_threshold", 20.0)
        self._min_interval_ms = config.params.get(
            "min_signal_interval_ms", 300_000
        )

    def on_tick(self, tick: NormalizedTick) -> Signal | None:  # noqa: C901
        if getattr(self, "_disabled", False):
            return None

        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        # --- Required indicator values ---
        adx = indicators.get("adx_14")
        ema_9 = indicators.get("ema_9")
        ema_21 = indicators.get("ema_21")
        fib_618 = indicators.get(self._entry_fib_key)
        fib_500 = indicators.get("fib_500")
        fib_786 = indicators.get("fib_786")
        fib_swing_high = indicators.get("fib_swing_high")
        fib_swing_low = indicators.get("fib_swing_low")

        # Need all Fibonacci levels and trend indicators
        if any(v is None for v in (adx, ema_9, ema_21, fib_618, fib_786, fib_swing_high)):
            return None

        # --- Uptrend filter ---
        # ADX must confirm a meaningful trend
        if adx < self._adx_threshold:  # type: ignore[operator]
            return None

        # EMA_9 > EMA_21 confirms bullish trend direction
        if ema_9 <= ema_21:  # type: ignore[operator]
            return None

        price = tick.price
        symbol = tick.symbol

        # --- Touch detection ---
        # Track if price recently dipped to or below the entry Fibonacci level
        if price <= fib_618:  # type: ignore[operator]
            self._near_fib_618[symbol] = True
            return None

        # --- Bounce confirmation ---
        # Price was recently at/below fib_618 and has now recovered above it
        if not self._near_fib_618.get(symbol, False):
            return None

        # Reset touch state -- one signal per touch
        self._near_fib_618[symbol] = False

        # --- Cooldown check ---
        now = tick.timestamp
        last = self._last_signal_time.get(symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        # --- Confidence scoring ---
        # Base confidence from ADX strength (normalized 0-1)
        adx_score = min(1.0, (adx - self._adx_threshold) / 30.0)  # type: ignore[operator]

        # Bonus: if price also bounced near the 50% level (fib_500),
        # confidence is higher because multiple Fibonacci levels converge
        fib_confluence = 0.0
        if fib_500 is not None and fib_swing_low is not None:
            swing_range = fib_swing_high - fib_swing_low  # type: ignore[operator]
            if swing_range > 0:
                # How close was the low to fib_500? (within 2% of swing range)
                closeness = abs(price - fib_500) / swing_range  # type: ignore[operator]
                if closeness < 0.05:
                    fib_confluence = 0.15

        confidence = 0.50 + 0.25 * adx_score + fib_confluence

        sid = self.config.strategy_id if self.config else ""
        self._last_signal_time[symbol] = now

        return Signal(
            strategy_id=sid,
            symbol=symbol,
            signal_type=SignalType.BUY,
            price=price,
            confidence=confidence,
            metadata={
                "adx": adx,
                "ema_9": ema_9,
                "ema_21": ema_21,
                "fib_618": fib_618,
                "fib_786": fib_786,
                "fib_swing_high": fib_swing_high,
                "take_profit": fib_swing_high,
                "stop_loss": fib_786,
            },
        )

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust Fibonacci parameters based on market regime.

        CRISIS: Disable strategy entirely.
        HIGH_VOL_RANGE: Use 50% retracement instead of 61.8% (tighter entry).
        TRENDING_UP: Use default 61.8% entry level.
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        if regime == MarketRegime.HIGH_VOL_RANGE:
            # In volatile conditions, use shallower retracement (50%)
            self._entry_fib_key = "fib_500"
        else:
            self._entry_fib_key = "fib_618"

    def on_stop(self) -> None:
        self._near_fib_618.clear()
        self._last_signal_time.clear()

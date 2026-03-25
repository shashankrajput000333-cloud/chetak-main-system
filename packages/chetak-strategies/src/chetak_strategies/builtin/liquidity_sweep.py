"""Liquidity Sweep Strategy -- ICT-style false breakout reversal.

Entry: After a sweep of key liquidity level (prev high/low, daily open, round numbers)
where price briefly pierces the level to trigger stops, then reverses.
- BUY on sweep below (stop hunt of lows then reversal up)
- SELL on sweep above (stop hunt of highs then reversal down)

Stop loss: Beyond the sweep extreme (tight stop).
Take profit: Opposite key level or 2x the sweep distance.
Cooldown: 10-minute minimum between signals per symbol.

Regime affinity:
- LOW_VOL_RANGE: 1.2 (sweeps are most reliable in range-bound markets)
- HIGH_VOL_RANGE: 0.5 (noisy sweeps, harder to distinguish)
- TRENDING: 0.3 (breakouts are real more often)
- CRISIS: 0.0 (disabled)

Q-Logic layer -- zero infra imports.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.indicators.liquidity_levels import (
    LiquidityLevelDetector,
    SweepEvent,
)
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("liquidity_sweep")
class LiquiditySweepStrategy(BaseStrategy):
    """ICT-style liquidity sweep reversal strategy."""

    name = "liquidity_sweep"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.2,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 0.3,
        MarketRegime.TRENDING_DOWN: 0.3,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._disabled: bool = False

        # Config params (overridden in on_start)
        self._sweep_tolerance_pct: float = 0.3
        self._confirmation_bars: int = 5
        self._cooldown_ms: int = 600_000
        self._min_atr_filter: float = 0.0
        self._target_multiple: float = 2.0
        self._round_number_interval: float = 50.0

        # Per-symbol state
        self._detector: LiquidityLevelDetector | None = None
        self._last_signal_at: dict[str, int] = {}
        self._daily_levels_set: dict[str, bool] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._sweep_tolerance_pct = config.params.get("sweep_tolerance_pct", 0.3)
        self._confirmation_bars = config.params.get("confirmation_bars", 5)
        self._cooldown_ms = config.params.get("cooldown_ms", 600_000)
        self._min_atr_filter = config.params.get("min_atr_filter", 0.0)
        self._target_multiple = config.params.get("target_multiple", 2.0)
        self._round_number_interval = config.params.get("round_number_interval", 50.0)

        self._detector = LiquidityLevelDetector(
            sweep_tolerance_pct=self._sweep_tolerance_pct,
            confirmation_bars=self._confirmation_bars,
            round_number_interval=self._round_number_interval,
        )

    def _ensure_daily_levels(self, symbol: str) -> bool:
        """Set daily levels from _daily_ohlc if available. Returns True if set."""
        if self._daily_levels_set.get(symbol, False):
            return True

        daily = getattr(self, "_daily_ohlc", None)
        if daily is None:
            return False

        if self._detector is None:
            return False

        self._detector.set_daily_levels(
            symbol=symbol,
            prev_high=getattr(daily, "high", None),
            prev_low=getattr(daily, "low", None),
            daily_open=getattr(daily, "open", None),
        )
        self._daily_levels_set[symbol] = True
        return True

    def on_tick(self, tick: NormalizedTick) -> Signal | None:  # noqa: C901
        if getattr(self, "_disabled", False):
            return None

        if self._detector is None:
            return None

        sym = tick.symbol

        # Require daily OHLC data for key levels
        if not self._ensure_daily_levels(sym):
            return None

        # Get indicators (ATR for filtering, volume_ratio for context)
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)

        # Use tick price as high/low proxy (tick-level granularity)
        # In production, the engine injects per-candle OHLC via indicator state
        high = tick.price
        low = tick.price
        volume = float(tick.volume) if tick.volume else 0.0

        # If we have ATR from indicators, use it for a minimum volatility filter
        atr = indicators.get("atr_14") if indicators else None
        if self._min_atr_filter > 0 and atr is not None and atr < self._min_atr_filter:
            # Update history even when filtered (keeps detector state current)
            self._detector.update(sym, tick.price, high, low, volume)
            return None

        # Update detector with current bar data
        self._detector.update(sym, tick.price, high, low, volume)

        # Check for sweep
        sweep = self._detector.detect_sweep(sym)
        if sweep is None:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(sym, 0)
        if now - last < self._cooldown_ms:
            return None

        # Build signal
        return self._build_signal(tick, sweep, atr)

    def _build_signal(
        self,
        tick: NormalizedTick,
        sweep: SweepEvent,
        atr: float | None,
    ) -> Signal:
        """Construct a Signal from a confirmed sweep event."""
        sid = self.config.strategy_id if self.config else ""
        sym = tick.symbol
        now = tick.timestamp

        # Determine signal direction from sweep
        if sweep.entry_direction == "BUY":
            signal_type = SignalType.BUY
            # Stop below sweep extreme (the wick low)
            stop = sweep.sweep_extreme
            # Target: distance from level to extreme, multiplied
            sweep_dist = abs(sweep.level.price - sweep.sweep_extreme)
            target = tick.price + sweep_dist * self._target_multiple
        else:
            signal_type = SignalType.SELL
            # Stop above sweep extreme (the wick high)
            stop = sweep.sweep_extreme
            sweep_dist = abs(sweep.sweep_extreme - sweep.level.price)
            target = tick.price - sweep_dist * self._target_multiple

        # Confidence based on level strength and sweep characteristics
        confidence = min(1.0, 0.5 + sweep.level.strength * 0.4)

        self._last_signal_at[sym] = now

        return Signal(
            strategy_id=sid,
            symbol=sym,
            signal_type=signal_type,
            price=tick.price,
            confidence=confidence,
            timestamp=now,
            metadata={
                "level_price": sweep.level.price,
                "level_type": sweep.level.level_type,
                "sweep_direction": sweep.sweep_direction,
                "sweep_extreme": sweep.sweep_extreme,
                "stop": stop,
                "target": target,
                "atr": atr,
            },
        )

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust parameters based on market regime.

        CRISIS: Disable strategy entirely.
        HIGH_VOL_RANGE: Tighten sweep tolerance (reduce false positives).
        LOW_VOL_RANGE: Widen tolerance slightly (sweeps are more reliable).
        TRENDING: Use defaults (already low affinity reduces position size).
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_tol = cfg.get("sweep_tolerance_pct", 0.3)

        if regime == MarketRegime.HIGH_VOL_RANGE:
            # Tighter tolerance in volatile conditions
            new_tol = default_tol * 0.7
        elif regime == MarketRegime.LOW_VOL_RANGE:
            # Slightly wider tolerance in calm markets
            new_tol = default_tol * 1.2
        else:
            new_tol = default_tol

        self._sweep_tolerance_pct = new_tol
        # Recreate detector with adjusted tolerance
        if self._detector is not None:
            old_detector = self._detector
            self._detector = LiquidityLevelDetector(
                sweep_tolerance_pct=new_tol,
                confirmation_bars=self._confirmation_bars,
                round_number_interval=self._round_number_interval,
            )
            # Preserve key levels from old detector
            self._detector._key_levels = old_detector._key_levels
            self._detector._price_history = old_detector._price_history
            self._detector._high_history = old_detector._high_history
            self._detector._low_history = old_detector._low_history
            self._detector._volume_history = old_detector._volume_history

    def on_stop(self) -> None:
        if self._detector is not None:
            self._detector.clear()
        self._last_signal_at.clear()
        self._daily_levels_set.clear()

"""Supertrend Trend Follower -- ATR-based trend following with flip signals.

Entry BUY:  Supertrend trend flips from -1 (bearish) to +1 (bullish)
Entry SELL: Supertrend trend flips from +1 (bullish) to -1 (bearish)
Uses ATR from indicator engine; tracks candle high/low from tick buffer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine, Supertrend
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@dataclass
class _CandleBuffer:
    """Lightweight buffer to track high/low from tick prices."""

    high: float = 0.0
    low: float = float("inf")
    close: float = 0.0
    tick_count: int = 0
    candle_ticks: int = 10  # ticks per synthetic candle

    def update(self, price: float) -> bool:
        """Add tick price. Returns True when candle completes."""
        if self.tick_count == 0:
            self.high = price
            self.low = price
        else:
            self.high = max(self.high, price)
            self.low = min(self.low, price)
        self.close = price
        self.tick_count += 1

        if self.tick_count >= self.candle_ticks:
            return True
        return False

    def reset(self) -> None:
        """Reset for next candle."""
        self.high = 0.0
        self.low = float("inf")
        self.close = 0.0
        self.tick_count = 0


@register_strategy("supertrend_follow")
class SupertrendFollowStrategy(BaseStrategy):
    """Supertrend trend follower using ATR-based adaptive bands."""

    name = "supertrend_follow"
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
        self._supertrend_period: int = 10
        self._supertrend_multiplier: float = 3.0
        self._min_interval_ms: int = 300_000
        self._candle_ticks: int = 10
        self._multiplier: float = 3.0
        self._last_signal_at: dict[str, int] = {}
        self._supertrends: dict[str, Supertrend] = {}
        self._candle_buffers: dict[str, _CandleBuffer] = {}
        self._prev_trend: dict[str, int] = {}
        self._disabled: bool = False

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._supertrend_period = config.params.get("supertrend_period", 10)
        self._supertrend_multiplier = config.params.get(
            "supertrend_multiplier", 3.0
        )
        self._multiplier = self._supertrend_multiplier
        self._min_interval_ms = config.params.get("min_signal_interval_ms", 300_000)
        self._candle_ticks = config.params.get("candle_ticks", 10)

    def _get_supertrend(self, symbol: str) -> Supertrend:
        """Get or create Supertrend instance for symbol."""
        if symbol not in self._supertrends:
            self._supertrends[symbol] = Supertrend(
                period=self._supertrend_period,
                multiplier=self._supertrend_multiplier,
            )
        return self._supertrends[symbol]

    def _get_candle_buffer(self, symbol: str) -> _CandleBuffer:
        """Get or create candle buffer for symbol."""
        if symbol not in self._candle_buffers:
            self._candle_buffers[symbol] = _CandleBuffer(
                candle_ticks=self._candle_ticks,
            )
        return self._candle_buffers[symbol]

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        if getattr(self, "_disabled", False):
            return None
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)

        # Accumulate ticks into candle buffer
        buf = self._get_candle_buffer(tick.symbol)
        candle_complete = buf.update(tick.price)

        if not candle_complete:
            return None

        # Need ATR from indicator engine
        atr = indicators.get("atr_14") if indicators else None
        if atr is None or atr <= 0:
            buf.reset()
            return None

        # Update Supertrend with completed candle
        st = self._get_supertrend(tick.symbol)
        result = st.update(buf.high, buf.low, buf.close, atr)
        buf.reset()

        current_trend = int(result["trend"])
        prev = self._prev_trend.get(tick.symbol)
        self._prev_trend[tick.symbol] = current_trend

        # Need previous trend to detect flip
        if prev is None:
            return None

        # No flip -- no signal
        if current_trend == prev:
            return None

        # Cooldown check
        now = tick.timestamp
        last = self._last_signal_at.get(tick.symbol, 0)
        if now - last < self._min_interval_ms:
            return None

        sid = self.config.strategy_id if self.config else ""

        # Trend flipped bullish
        if current_trend == 1 and prev == -1:
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.BUY,
                price=tick.price,
                confidence=0.75,
                metadata={
                    "supertrend": result["supertrend"],
                    "upper_band": result["upper_band"],
                    "lower_band": result["lower_band"],
                    "atr": atr,
                },
            )

        # Trend flipped bearish
        if current_trend == -1 and prev == 1:
            self._last_signal_at[tick.symbol] = now
            return Signal(
                strategy_id=sid,
                symbol=tick.symbol,
                signal_type=SignalType.SELL,
                price=tick.price,
                confidence=0.75,
                metadata={
                    "supertrend": result["supertrend"],
                    "upper_band": result["upper_band"],
                    "lower_band": result["lower_band"],
                    "atr": atr,
                },
            )

        return None

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Adjust Supertrend parameters based on market regime.

        CRISIS: Disable strategy entirely.
        LOW_VOL_RANGE: More candle ticks (+5), higher multiplier (+0.5).
        TRENDING_UP/DOWN: Lower multiplier (-0.5, min 1.5) for tighter bands.
        Other: Restore config defaults.
        """
        self._disabled = regime == MarketRegime.CRISIS
        if self._disabled:
            return

        cfg = self.config.params if self.config else {}
        default_candle = cfg.get("candle_ticks", 10)
        default_mult = cfg.get("supertrend_multiplier", 3.0)

        if regime == MarketRegime.LOW_VOL_RANGE:
            self._candle_ticks = default_candle + 5
            self._multiplier = default_mult + 0.5
        elif regime in (MarketRegime.TRENDING_UP, MarketRegime.TRENDING_DOWN):
            self._candle_ticks = default_candle
            self._multiplier = max(1.5, default_mult - 0.5)
        else:
            self._candle_ticks = default_candle
            self._multiplier = default_mult

    def on_stop(self) -> None:
        self._supertrends.clear()
        self._candle_buffers.clear()
        self._prev_trend.clear()
        self._last_signal_at.clear()

"""Gap-and-Go Strategy -- trades continuation after pre-open auction gap.

On first tick per symbol: compute gap_pct from previous close.
Filter: gap must be within [min_gap_pct, max_gap_pct] range.
Wait hold_minutes before entry, then verify gap hasn't filled >50%.
Requires volume_ratio >= volume_threshold.
Max 1 trade per symbol per day.
"""
from __future__ import annotations

from typing import Any

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.indicators import IndicatorEngine
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import register_strategy


@register_strategy("gap_and_go")
class GapAndGoStrategy(BaseStrategy):
    """Trades gap continuation after pre-open auction."""

    name = "gap_and_go"
    version = "1.0.0"
    regime_affinity = {
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.LOW_VOL_RANGE: 0.2,
        MarketRegime.HIGH_VOL_RANGE: 1.0,
        MarketRegime.CRISIS: 0.0,
    }

    def __init__(self) -> None:
        super().__init__()
        self._indicator_engine = IndicatorEngine()
        self._disabled: bool = False

        # Config params
        self._min_gap_pct: float = 1.0
        self._max_gap_pct: float = 5.0
        self._hold_minutes: int = 5
        self._volume_threshold: float = 1.5
        self._max_entry_offset_ms: int = 2_700_000  # 45 min

        # Per-symbol state
        self._gap_pct: dict[str, float] = {}
        self._gap_direction: dict[str, str] = {}  # "up" or "down"
        self._first_price: dict[str, float] = {}
        self._first_ts: dict[str, int] = {}
        self._traded_today: dict[str, bool] = {}

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config
        self._min_gap_pct = config.params.get("min_gap_pct", 1.0)
        self._max_gap_pct = config.params.get("max_gap_pct", 5.0)
        self._hold_minutes = config.params.get("hold_minutes", 5)
        self._volume_threshold = config.params.get("volume_threshold", 1.5)
        self._max_entry_offset_ms = config.params.get(
            "max_entry_offset_ms", 2_700_000
        )

    def on_tick(self, tick: NormalizedTick) -> Signal | None:  # noqa: C901
        if getattr(self, "_disabled", False):
            return None

        sym = tick.symbol

        # Already traded this symbol today
        if self._traded_today.get(sym, False):
            return None

        # Require daily OHLC data
        daily = getattr(self, "_daily_ohlc", None)
        if daily is None:
            return None

        prev_close = daily.close

        # First tick per symbol: compute gap and validate size
        if sym not in self._first_ts:
            self._first_ts[sym] = tick.timestamp
            self._first_price[sym] = tick.price

            gap_pct = (tick.price - prev_close) / prev_close * 100.0
            abs_gap = abs(gap_pct)

            if abs_gap < self._min_gap_pct or abs_gap > self._max_gap_pct:
                # Mark as traded to skip all future ticks for this symbol
                self._traded_today[sym] = True
                return None

            self._gap_pct[sym] = gap_pct
            self._gap_direction[sym] = "up" if gap_pct > 0 else "down"
            return None

        # Check entry time window
        elapsed_ms = tick.timestamp - self._first_ts[sym]
        if elapsed_ms > self._max_entry_offset_ms:
            self._traded_today[sym] = True
            return None

        # Wait for hold period
        hold_ms = self._hold_minutes * 60 * 1000
        if elapsed_ms < hold_ms:
            return None

        # Gap direction must still be known (not filtered out)
        if sym not in self._gap_pct:
            return None

        # Check gap hasn't filled >50%
        original_gap = self._first_price[sym] - prev_close
        current_gap = tick.price - prev_close
        if abs(original_gap) > 0:
            fill_ratio = current_gap / original_gap
            if fill_ratio < 0.5:
                self._traded_today[sym] = True
                return None

        # Volume filter
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        if not indicators:
            return None

        vol_ratio = indicators.get("volume_ratio")
        if vol_ratio is None or vol_ratio < self._volume_threshold:
            return None

        # Generate signal
        sid = self.config.strategy_id if self.config else ""
        gap_pct = self._gap_pct[sym]
        direction = self._gap_direction[sym]
        gap_size = self._first_price[sym] - prev_close

        # Stop at 50% gap fill level
        stop_price = prev_close + gap_size * 0.5

        # Target: gap projection (price continues in gap direction)
        if direction == "up":
            target = tick.price + abs(gap_size)
            signal_type = SignalType.BUY
        else:
            target = tick.price - abs(gap_size)
            signal_type = SignalType.SELL

        confidence = min(1.0, abs(gap_pct) / self._max_gap_pct)

        self._traded_today[sym] = True
        return Signal(
            strategy_id=sid,
            symbol=sym,
            signal_type=signal_type,
            price=tick.price,
            confidence=confidence,
            metadata={
                "gap_pct": gap_pct,
                "stop": stop_price,
                "target": target,
            },
        )

    def adjust_for_regime(self, regime: Any, hurst: float = 0.5) -> None:
        """Disable in CRISIS regime."""
        self._disabled = regime == MarketRegime.CRISIS

    def on_stop(self) -> None:
        self._gap_pct.clear()
        self._gap_direction.clear()
        self._first_price.clear()
        self._first_ts.clear()
        self._traded_today.clear()

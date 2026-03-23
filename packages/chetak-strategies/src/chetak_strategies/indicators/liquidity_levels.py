"""Liquidity level detection and sweep identification.

Identifies key levels where stop-losses cluster:
- Previous session high/low
- Daily open
- Round numbers (nearest 50/100 multiples)

Detects sweeps: price briefly pierces level then reverses.

Q-Logic layer -- zero infra imports.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class KeyLevel:
    """A price level where liquidity likely clusters."""

    price: float
    level_type: str  # "prev_high", "prev_low", "daily_open", "round_50", "round_100"
    strength: float  # 0-1 importance


@dataclass(frozen=True, slots=True)
class SweepEvent:
    """A detected liquidity sweep."""

    level: KeyLevel
    sweep_direction: str  # "above" (swept highs) or "below" (swept lows)
    sweep_extreme: float  # How far price pierced
    reversal_confirmed: bool
    entry_direction: str  # "BUY" (sweep below, reversal up) or "SELL" (sweep above, reversal down)


class LiquidityLevelDetector:
    """Detects key levels and identifies sweep events.

    A sweep occurs when:
    1. Price pierces a key level by < sweep_tolerance_pct
    2. Within confirmation_bars, price returns inside the range
    3. Volume on the sweep bar is above average (stop triggers)

    Parameters
    ----------
    sweep_tolerance_pct:
        Maximum pierce depth as a percentage. Beyond this, treat as real breakout.
    confirmation_bars:
        Number of bars to look back for sweep detection.
    round_number_interval:
        Interval for round number levels (default 50.0 for INR equities).
    """

    def __init__(
        self,
        sweep_tolerance_pct: float = 0.3,
        confirmation_bars: int = 5,
        round_number_interval: float = 50.0,
    ) -> None:
        self._sweep_tol = sweep_tolerance_pct / 100.0
        self._confirm_bars = confirmation_bars
        self._round_interval = round_number_interval
        # Per-symbol state
        self._key_levels: dict[str, list[KeyLevel]] = {}
        self._price_history: dict[str, deque[float]] = {}
        self._high_history: dict[str, deque[float]] = {}
        self._low_history: dict[str, deque[float]] = {}
        self._volume_history: dict[str, deque[float]] = {}
        self._max_bars: int = 100

    def set_daily_levels(
        self,
        symbol: str,
        prev_high: float | None = None,
        prev_low: float | None = None,
        daily_open: float | None = None,
    ) -> None:
        """Set daily reference levels for a symbol (called with DailyOHLC data)."""
        levels: list[KeyLevel] = []
        if prev_high is not None and prev_high > 0:
            levels.append(KeyLevel(price=prev_high, level_type="prev_high", strength=0.9))
        if prev_low is not None and prev_low > 0:
            levels.append(KeyLevel(price=prev_low, level_type="prev_low", strength=0.9))
        if daily_open is not None and daily_open > 0:
            levels.append(KeyLevel(price=daily_open, level_type="daily_open", strength=0.7))
        self._key_levels[symbol] = levels

    def _add_round_levels(self, symbol: str, current_price: float) -> None:
        """Add round number levels near current price."""
        if symbol not in self._key_levels:
            self._key_levels[symbol] = []

        # Remove old round levels
        self._key_levels[symbol] = [
            lvl for lvl in self._key_levels[symbol]
            if lvl.level_type not in ("round_50", "round_100")
        ]

        # Add nearest round numbers within 5% of current price
        for interval, level_type in [
            (self._round_interval, "round_50"),
            (self._round_interval * 2, "round_100"),
        ]:
            below = (current_price // interval) * interval
            above = below + interval
            if current_price > 0 and abs(current_price - below) / current_price < 0.05:
                self._key_levels[symbol].append(
                    KeyLevel(price=below, level_type=level_type, strength=0.5)
                )
            if current_price > 0 and abs(above - current_price) / current_price < 0.05:
                self._key_levels[symbol].append(
                    KeyLevel(price=above, level_type=level_type, strength=0.5)
                )

    def update(
        self,
        symbol: str,
        price: float,
        high: float,
        low: float,
        volume: float = 0.0,
    ) -> None:
        """Update price history for sweep detection."""
        if symbol not in self._price_history:
            self._price_history[symbol] = deque(maxlen=self._max_bars)
            self._high_history[symbol] = deque(maxlen=self._max_bars)
            self._low_history[symbol] = deque(maxlen=self._max_bars)
            self._volume_history[symbol] = deque(maxlen=self._max_bars)

        self._price_history[symbol].append(price)
        self._high_history[symbol].append(high)
        self._low_history[symbol].append(low)
        self._volume_history[symbol].append(volume)
        self._add_round_levels(symbol, price)

    def detect_sweep(self, symbol: str) -> SweepEvent | None:
        """Check if a sweep just occurred at any key level.

        Returns the most significant sweep (highest strength) if multiple detected.
        """
        if symbol not in self._key_levels or symbol not in self._price_history:
            return None

        prices = list(self._price_history[symbol])
        highs = list(self._high_history[symbol])
        lows = list(self._low_history[symbol])
        volumes = list(self._volume_history[symbol])

        if len(prices) < self._confirm_bars + 2:
            return None

        # Average volume for reference (last 20 bars)
        recent_vols = volumes[-20:]
        avg_volume = sum(recent_vols) / max(len(recent_vols), 1) if recent_vols else 0.0

        best_sweep: SweepEvent | None = None
        best_strength = 0.0

        for level in self._key_levels[symbol]:
            sweep = self._check_level_sweep(
                level, prices, highs, lows, volumes, avg_volume,
            )
            if sweep is not None and level.strength > best_strength:
                best_sweep = sweep
                best_strength = level.strength

        return best_sweep

    def _check_level_sweep(
        self,
        level: KeyLevel,
        prices: list[float],
        highs: list[float],
        lows: list[float],
        volumes: list[float],
        avg_volume: float,
    ) -> SweepEvent | None:
        """Check if price swept a specific level and reversed."""
        n = len(prices)
        current_price = prices[-1]

        # Check for sweep ABOVE level (price pierced above, now back below = SELL setup)
        for i in range(max(n - self._confirm_bars - 1, 1), n - 1):
            if highs[i] > level.price:
                pierce_pct = (highs[i] - level.price) / level.price
                if 0 < pierce_pct <= self._sweep_tol:
                    # Check reversal: current price back below level
                    if current_price < level.price:
                        # Volume check on sweep bar (skip if avg_volume is zero)
                        vol_ok = avg_volume <= 0 or volumes[i] > avg_volume * 1.3
                        if vol_ok:
                            return SweepEvent(
                                level=level,
                                sweep_direction="above",
                                sweep_extreme=highs[i],
                                reversal_confirmed=True,
                                entry_direction="SELL",
                            )

        # Check for sweep BELOW level (price pierced below, now back above = BUY setup)
        for i in range(max(n - self._confirm_bars - 1, 1), n - 1):
            if lows[i] < level.price:
                pierce_pct = (level.price - lows[i]) / level.price
                if 0 < pierce_pct <= self._sweep_tol:
                    if current_price > level.price:
                        vol_ok = avg_volume <= 0 or volumes[i] > avg_volume * 1.3
                        if vol_ok:
                            return SweepEvent(
                                level=level,
                                sweep_direction="below",
                                sweep_extreme=lows[i],
                                reversal_confirmed=True,
                                entry_direction="BUY",
                            )

        return None

    def clear(self, symbol: str | None = None) -> None:
        """Clear state for a symbol or all symbols."""
        if symbol is not None:
            self._key_levels.pop(symbol, None)
            self._price_history.pop(symbol, None)
            self._high_history.pop(symbol, None)
            self._low_history.pop(symbol, None)
            self._volume_history.pop(symbol, None)
        else:
            self._key_levels.clear()
            self._price_history.clear()
            self._high_history.clear()
            self._low_history.clear()
            self._volume_history.clear()

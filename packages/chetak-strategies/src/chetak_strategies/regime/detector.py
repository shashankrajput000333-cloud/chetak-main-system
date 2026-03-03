"""Market Regime Detector -- classifies market conditions from price data.

Pure math module. ZERO infrastructure imports (QCLAW Logic layer).

Uses ATR ratio, ADX, price position vs moving averages, and Hurst exponent
to classify the current market regime for each symbol.

Regimes:
    LOW_VOL_RANGE:   Sideways, low ATR (mean-reversion favorable)
    HIGH_VOL_RANGE:  Sideways, high ATR (range-bound but volatile)
    TRENDING_UP:     Strong uptrend (momentum favorable)
    TRENDING_DOWN:   Strong downtrend (momentum favorable)
    CRISIS:          Extreme volatility (>3x normal ATR, reduce exposure)
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

import numpy as np

from chetak_strategies.regime.hurst import compute_hurst

__all__ = ["MarketRegime", "RegimeDetector"]


class MarketRegime(str, Enum):
    LOW_VOL_RANGE = "low_vol_range"
    HIGH_VOL_RANGE = "high_vol_range"
    TRENDING_UP = "trending_up"
    TRENDING_DOWN = "trending_down"
    CRISIS = "crisis"


@dataclass(slots=True)
class _SymbolState:
    """Internal per-symbol tracking state."""

    prices: deque[float]
    highs: deque[float]
    lows: deque[float]
    true_ranges: deque[float]
    atr_values: deque[float]
    regime: MarketRegime = MarketRegime.LOW_VOL_RANGE
    regime_ticks: int = 0
    prev_close: float = 0.0
    tick_count: int = 0
    hurst: float = 0.5
    regime_confidence: float = 0.0


class RegimeDetector:
    """Detects market regime using ATR ratio + ADX + price position vs MAs.

    Pure math, no infra imports. Updates on each tick.

    Usage::

        detector = RegimeDetector()
        regime = detector.on_tick("RELIANCE", Decimal("2500"), 1000)
        if regime == MarketRegime.CRISIS:
            # reduce position sizes
    """

    def __init__(
        self,
        atr_period: int = 14,
        adx_period: int = 14,
        ma_period: int = 50,
        crisis_atr_multiplier: float = 3.0,
        high_vol_threshold: float = 1.5,
        adx_trend_threshold: float = 25.0,
        hurst_period: int = 100,
    ) -> None:
        self._atr_period = atr_period
        self._adx_period = adx_period
        self._ma_period = ma_period
        self._crisis_mult = crisis_atr_multiplier
        self._high_vol_thresh = high_vol_threshold
        self._adx_trend_thresh = adx_trend_threshold
        self._hurst_period = hurst_period
        self._states: dict[str, _SymbolState] = {}

    def _get_state(self, symbol: str) -> _SymbolState:
        if symbol not in self._states:
            max_len = max(
                self._atr_period, self._adx_period, self._ma_period,
                self._hurst_period,
            ) + 10
            self._states[symbol] = _SymbolState(
                prices=deque(maxlen=max_len),
                highs=deque(maxlen=max_len),
                lows=deque(maxlen=max_len),
                true_ranges=deque(maxlen=self._atr_period),
                atr_values=deque(maxlen=max_len),
            )
        return self._states[symbol]

    def on_tick(self, symbol: str, price: Decimal | float, volume: int = 0) -> MarketRegime:
        """Process a new tick and classify market regime.

        For best accuracy, call with every tick. Uses tick prices as
        approximate high/low (intraday bars would be more precise but
        this works for real-time regime detection).
        """
        p = float(price)
        state = self._get_state(symbol)
        state.tick_count += 1

        state.prices.append(p)
        state.highs.append(p)
        state.lows.append(p)

        # True Range calculation (needs previous close)
        if state.prev_close > 0:
            tr = max(
                p - p,  # H - L (same for tick)
                abs(p - state.prev_close),
                abs(p - state.prev_close),
            )
            # For tick data, use abs price change as proxy for TR
            tr = abs(p - state.prev_close)
            state.true_ranges.append(tr)
        state.prev_close = p

        # Need enough data for indicators
        min_data = max(self._atr_period, self._ma_period) + 1
        if len(state.prices) < min_data:
            return state.regime

        # Compute ATR (simple average of true ranges)
        atr = self._compute_atr(state)
        state.atr_values.append(atr)

        # Compute long-term average ATR for ratio
        atr_ratio = self._compute_atr_ratio(state, atr)

        # Compute ADX approximation (using directional movement)
        adx = self._compute_adx_approx(state)

        # Moving average for trend direction
        ma = sum(list(state.prices)[-self._ma_period:]) / self._ma_period
        price_vs_ma = (p - ma) / ma if ma > 0 else 0.0

        # Compute Hurst exponent every 50 ticks (performance)
        if state.tick_count % 50 == 0 and len(state.prices) >= 20:
            prices_arr = np.array(list(state.prices), dtype=np.float64)
            state.hurst = compute_hurst(prices_arr, max_lag=min(20, len(prices_arr) // 2))

        # Classify regime (returns regime + confidence)
        new_regime, confidence = self._classify(atr_ratio, adx, price_vs_ma, state.hurst)
        state.regime_confidence = confidence

        if new_regime != state.regime:
            state.regime = new_regime
            state.regime_ticks = 0
        state.regime_ticks += 1

        return new_regime

    def _compute_atr(self, state: _SymbolState) -> float:
        """Compute ATR as simple average of true ranges."""
        if not state.true_ranges:
            return 0.0
        return sum(state.true_ranges) / len(state.true_ranges)

    def _compute_atr_ratio(self, state: _SymbolState, current_atr: float) -> float:
        """Ratio of current ATR to historical average ATR."""
        if len(state.atr_values) < 2:
            return 1.0
        avg_atr = sum(state.atr_values) / len(state.atr_values)
        if avg_atr <= 0:
            return 1.0
        return current_atr / avg_atr

    def _compute_adx_approx(self, state: _SymbolState) -> float:
        """Approximate ADX from price directional movement.

        Uses the smoothed directional index approach:
        - +DM = price increase (positive move)
        - -DM = price decrease (negative move)
        - DX = abs(+DI - -DI) / (+DI + -DI) * 100
        """
        prices = list(state.prices)
        if len(prices) < self._adx_period + 1:
            return 0.0

        recent = prices[-(self._adx_period + 1):]
        pos_dm_sum = 0.0
        neg_dm_sum = 0.0
        for i in range(1, len(recent)):
            change = recent[i] - recent[i - 1]
            if change > 0:
                pos_dm_sum += change
            else:
                neg_dm_sum += abs(change)

        total = pos_dm_sum + neg_dm_sum
        if total <= 0:
            return 0.0
        dx = abs(pos_dm_sum - neg_dm_sum) / total * 100.0
        return dx

    def _classify(
        self,
        atr_ratio: float,
        adx: float,
        price_vs_ma: float,
        hurst: float = 0.5,
    ) -> tuple[MarketRegime, float]:
        """Classify regime from computed indicators.

        Returns:
            Tuple of (regime, confidence) where confidence is in [0, 1].
        """
        # Crisis: extreme volatility
        if atr_ratio >= self._crisis_mult:
            conf = min(1.0, (atr_ratio - self._crisis_mult) / self._crisis_mult + 0.5)
            return MarketRegime.CRISIS, conf

        # Trending: ADX indicates trend AND price clearly above/below MA
        is_trending = adx >= self._adx_trend_thresh

        if is_trending:
            if price_vs_ma > 0.005:  # 0.5% above MA
                conf = min(1.0, (adx - self._adx_trend_thresh) / 25.0)
                if hurst > 0.6:  # Hurst confirms persistence
                    conf = min(1.0, conf + 0.2)
                return MarketRegime.TRENDING_UP, conf
            elif price_vs_ma < -0.005:
                conf = min(1.0, (adx - self._adx_trend_thresh) / 25.0)
                if hurst > 0.6:  # Hurst confirms persistence
                    conf = min(1.0, conf + 0.2)
                return MarketRegime.TRENDING_DOWN, conf

        # Low Hurst + low ADX -> strong mean-reversion signal
        if hurst < 0.4 and adx < 20:
            conf = min(1.0, (0.4 - hurst) * 3.0)
            return MarketRegime.LOW_VOL_RANGE, conf

        # Range-bound: high or low volatility
        if atr_ratio >= self._high_vol_thresh:
            conf = min(1.0, (atr_ratio - self._high_vol_thresh) / self._high_vol_thresh + 0.3)
            return MarketRegime.HIGH_VOL_RANGE, conf

        # Default: low vol range with low confidence
        conf = min(1.0, max(0.0, 1.0 - atr_ratio))
        return MarketRegime.LOW_VOL_RANGE, conf

    def get_regime(self, symbol: str) -> MarketRegime:
        """Get last computed regime for a symbol."""
        state = self._states.get(symbol)
        if state is None:
            return MarketRegime.LOW_VOL_RANGE
        return state.regime

    def get_regime_duration(self, symbol: str) -> int:
        """Ticks since last regime change for a symbol."""
        state = self._states.get(symbol)
        if state is None:
            return 0
        return state.regime_ticks

    def get_hurst(self, symbol: str) -> float:
        """Get last computed Hurst exponent for a symbol.

        Returns 0.5 (random walk assumption) if no data available.
        """
        state = self._states.get(symbol)
        if state is None:
            return 0.5
        return state.hurst

    def get_regime_confidence(self, symbol: str) -> float:
        """Get confidence score [0, 1] for current regime classification.

        Higher values indicate stronger signal from the classification
        boundary (e.g., ADX well above threshold for trending).
        """
        state = self._states.get(symbol)
        if state is None:
            return 0.0
        return state.regime_confidence

    def reset(self) -> None:
        """Clear all state for all symbols."""
        self._states.clear()

    def reset_symbol(self, symbol: str) -> None:
        """Clear state for a specific symbol."""
        self._states.pop(symbol, None)

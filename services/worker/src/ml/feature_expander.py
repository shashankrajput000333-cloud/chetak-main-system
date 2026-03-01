"""Multi-timeframe feature expansion for ML pipeline.

Auto-expands a base feature set across timeframes (1m, 5m, 15m, 1h, daily)
and lookback periods (5, 10, 20, 50).  Pure numpy — no infra deps.

Example:  11 base features x 5 timeframes x 4 lookback periods = 220 features.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

# -- Default base feature names ------------------------------------------------

_DEFAULT_BASE_FEATURES: tuple[str, ...] = (
    "rsi",
    "macd",
    "atr",
    "ema_spread",
    "bb_position",
    "vol_ratio",
    "momentum",
    "roc",
    "obv_slope",
    "vwap_deviation",
    "high_low_range",
)

_DEFAULT_TIMEFRAMES: tuple[str, ...] = ("1m", "5m", "15m", "1h", "daily")

_DEFAULT_LOOKBACK_PERIODS: tuple[int, ...] = (5, 10, 20, 50)


# -- FeatureSpec ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FeatureSpec:
    """Specification for multi-timeframe feature expansion."""

    base_features: tuple[str, ...] = _DEFAULT_BASE_FEATURES
    timeframes: tuple[str, ...] = _DEFAULT_TIMEFRAMES
    lookback_periods: tuple[int, ...] = _DEFAULT_LOOKBACK_PERIODS

    @property
    def total_features(self) -> int:
        return len(self.base_features) * len(self.timeframes) * len(self.lookback_periods)

    @property
    def feature_names(self) -> list[str]:
        names: list[str] = []
        for feat in self.base_features:
            for tf in self.timeframes:
                for period in self.lookback_periods:
                    names.append(f"{feat}_{tf}_{period}")
        return names


# -- Vectorised feature helpers ------------------------------------------------


def _ema(data: np.ndarray, period: int) -> np.ndarray:
    """Exponential moving average (Wilder-style seed)."""
    out = np.full_like(data, np.nan)
    n = len(data)
    if n < period:
        return out
    out[period - 1] = np.mean(data[:period])
    k = 2.0 / (period + 1)
    for i in range(period, n):
        out[i] = data[i] * k + out[i - 1] * (1.0 - k)
    return out


def _sma(data: np.ndarray, period: int) -> np.ndarray:
    """Simple moving average via cumulative-sum trick."""
    out = np.full_like(data, np.nan)
    n = len(data)
    if n < period:
        return out
    cs = np.cumsum(data)
    out[period - 1] = cs[period - 1] / period
    out[period:] = (cs[period:] - cs[:-period]) / period
    return out


def _compute_rsi(closes: np.ndarray, period: int) -> np.ndarray:
    """RSI using Wilder's smoothing."""
    out = np.full(len(closes), np.nan, dtype=np.float64)
    n = len(closes)
    if n < period + 1:
        return out

    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)

    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])

    if avg_loss == 0.0:
        out[period] = 100.0
    else:
        out[period] = 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)

    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0.0:
            out[i + 1] = 100.0
        else:
            out[i + 1] = 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    return out


def _compute_macd(closes: np.ndarray, period: int) -> np.ndarray:
    """MACD histogram.  *period* controls the signal-line EMA length."""
    ema_fast = _ema(closes, 12)
    ema_slow = _ema(closes, 26)
    macd_line = ema_fast - ema_slow

    valid_mask = ~np.isnan(macd_line)
    valid_idx = np.where(valid_mask)[0]
    sig_period = max(period, 2)  # at least 2 to avoid degenerate EMA
    if len(valid_idx) < sig_period:
        return np.full(len(closes), np.nan, dtype=np.float64)

    start = int(valid_idx[0])
    macd_valid = macd_line[start:]
    sig_segment = np.full_like(macd_valid, np.nan)
    sig_segment[sig_period - 1] = np.mean(macd_valid[:sig_period])
    k = 2.0 / (sig_period + 1)
    for i in range(sig_period, len(macd_valid)):
        sig_segment[i] = macd_valid[i] * k + sig_segment[i - 1] * (1.0 - k)

    signal = np.full(len(closes), np.nan, dtype=np.float64)
    signal[start:] = sig_segment
    return macd_line - signal


def _compute_atr(
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    period: int,
) -> np.ndarray:
    """ATR as percentage of close price."""
    n = len(closes)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < period + 1:
        return out

    tr = np.empty(n, dtype=np.float64)
    tr[0] = highs[0] - lows[0]
    for i in range(1, n):
        hl = highs[i] - lows[i]
        hc = abs(highs[i] - closes[i - 1])
        lc = abs(lows[i] - closes[i - 1])
        tr[i] = max(hl, hc, lc)

    atr_val = np.mean(tr[1 : period + 1])
    if closes[period] > 0.0:
        out[period] = atr_val / closes[period] * 100.0

    for i in range(period + 1, n):
        atr_val = (atr_val * (period - 1) + tr[i]) / period
        if closes[i] > 0.0:
            out[i] = atr_val / closes[i] * 100.0
    return out


def _compute_ema_spread(closes: np.ndarray, period: int) -> np.ndarray:
    """EMA(fast) / EMA(slow) - 1.  fast = period, slow = period * 2."""
    fast = _ema(closes, period)
    slow = _ema(closes, period * 2)
    out = np.full(len(closes), np.nan, dtype=np.float64)
    valid = (~np.isnan(fast)) & (~np.isnan(slow)) & (slow != 0.0)
    out[valid] = fast[valid] / slow[valid] - 1.0
    return out


def _compute_bb_position(closes: np.ndarray, period: int) -> np.ndarray:
    """(close - SMA) / (2 * stddev)."""
    n = len(closes)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < period:
        return out
    sma = _sma(closes, period)
    for i in range(period - 1, n):
        window = closes[i - period + 1 : i + 1]
        std = float(np.std(window, ddof=0))
        denom = 2.0 * std
        if denom > 0.0:
            out[i] = (closes[i] - sma[i]) / denom
        else:
            out[i] = 0.0
    return out


def _compute_vol_ratio(volumes: np.ndarray, period: int) -> np.ndarray:
    """volume / SMA(volume, period)."""
    sma = _sma(volumes, period)
    out = np.full(len(volumes), np.nan, dtype=np.float64)
    valid = (~np.isnan(sma)) & (sma > 0.0)
    out[valid] = volumes[valid] / sma[valid]
    return out


def _compute_momentum(closes: np.ndarray, period: int) -> np.ndarray:
    """close / close[n ago] - 1."""
    n = len(closes)
    out = np.full(n, np.nan, dtype=np.float64)
    if n <= period:
        return out
    prev = closes[:-period]
    valid = prev != 0.0
    result = np.full(len(prev), np.nan, dtype=np.float64)
    result[valid] = closes[period:][valid] / prev[valid] - 1.0
    out[period:] = result
    return out


def _compute_roc(closes: np.ndarray, period: int) -> np.ndarray:
    """Rate of change (same as momentum, pct form)."""
    return _compute_momentum(closes, period)


def _compute_obv_slope(
    closes: np.ndarray,
    volumes: np.ndarray,
    period: int,
) -> np.ndarray:
    """OBV rolling slope over *period* bars."""
    n = len(closes)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < 2:
        return out

    # Build OBV series
    obv = np.zeros(n, dtype=np.float64)
    direction = np.sign(np.diff(closes))
    obv[1:] = np.cumsum(direction * volumes[1:])

    if n < period:
        return out

    # Rolling slope via linear regression shortcut:  slope = cov(x, y) / var(x)
    x = np.arange(period, dtype=np.float64)
    x_mean = x.mean()
    x_var = np.var(x, ddof=0)
    if x_var == 0.0:
        return out

    for i in range(period - 1, n):
        window = obv[i - period + 1 : i + 1]
        y_mean = window.mean()
        cov = np.mean((x - x_mean) * (window - y_mean))
        out[i] = cov / x_var
    return out


def _compute_vwap_deviation(
    closes: np.ndarray,
    volumes: np.ndarray,
    period: int,
) -> np.ndarray:
    """(close - VWAP) / VWAP over rolling *period* bars."""
    n = len(closes)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < period:
        return out
    for i in range(period - 1, n):
        s = i - period + 1
        vol_window = volumes[s : i + 1]
        total_vol = vol_window.sum()
        if total_vol <= 0.0:
            continue
        vwap = np.sum(closes[s : i + 1] * vol_window) / total_vol
        if vwap > 0.0:
            out[i] = (closes[i] - vwap) / vwap
    return out


def _compute_high_low_range(
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    period: int,
) -> np.ndarray:
    """Rolling (high - low) / close over *period* bars."""
    n = len(closes)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < period:
        return out
    for i in range(period - 1, n):
        s = i - period + 1
        range_val = highs[s : i + 1].max() - lows[s : i + 1].min()
        if closes[i] > 0.0:
            out[i] = range_val / closes[i]
    return out


# -- FeatureExpander -----------------------------------------------------------

# Map feature name -> callable(opens, highs, lows, closes, volumes, period)
# Each returns np.ndarray of shape (N,).
_FeatureFunc = Callable[
    [np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, int],
    np.ndarray,
]


def _wrap_closes_only(
    fn: Callable[[np.ndarray, int], np.ndarray],
) -> _FeatureFunc:
    """Wrap a function that only needs (closes, period)."""
    def wrapper(
        _opens: np.ndarray,
        _highs: np.ndarray,
        _lows: np.ndarray,
        closes: np.ndarray,
        _volumes: np.ndarray,
        period: int,
    ) -> np.ndarray:
        return fn(closes, period)
    return wrapper


def _wrap_close_vol(
    fn: Callable[[np.ndarray, np.ndarray, int], np.ndarray],
) -> _FeatureFunc:
    """Wrap a function that needs (closes, volumes, period)."""
    def wrapper(
        _opens: np.ndarray,
        _highs: np.ndarray,
        _lows: np.ndarray,
        closes: np.ndarray,
        volumes: np.ndarray,
        period: int,
    ) -> np.ndarray:
        return fn(closes, volumes, period)
    return wrapper


def _wrap_vol_only(
    fn: Callable[[np.ndarray, int], np.ndarray],
) -> _FeatureFunc:
    """Wrap a function that needs (volumes, period)."""
    def wrapper(
        _opens: np.ndarray,
        _highs: np.ndarray,
        _lows: np.ndarray,
        _closes: np.ndarray,
        volumes: np.ndarray,
        period: int,
    ) -> np.ndarray:
        return fn(volumes, period)
    return wrapper


def _wrap_hlc(
    fn: Callable[[np.ndarray, np.ndarray, np.ndarray, int], np.ndarray],
) -> _FeatureFunc:
    """Wrap a function that needs (highs, lows, closes, period)."""
    def wrapper(
        _opens: np.ndarray,
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        _volumes: np.ndarray,
        period: int,
    ) -> np.ndarray:
        return fn(highs, lows, closes, period)
    return wrapper


_FEATURE_REGISTRY: dict[str, _FeatureFunc] = {
    "rsi": _wrap_closes_only(_compute_rsi),
    "macd": _wrap_closes_only(_compute_macd),
    "atr": _wrap_hlc(_compute_atr),
    "ema_spread": _wrap_closes_only(_compute_ema_spread),
    "bb_position": _wrap_closes_only(_compute_bb_position),
    "vol_ratio": _wrap_vol_only(_compute_vol_ratio),
    "momentum": _wrap_closes_only(_compute_momentum),
    "roc": _wrap_closes_only(_compute_roc),
    "obv_slope": _wrap_close_vol(_compute_obv_slope),
    "vwap_deviation": _wrap_close_vol(_compute_vwap_deviation),
    "high_low_range": _wrap_hlc(_compute_high_low_range),
}


class FeatureExpander:
    """Expand base features across multiple timeframes and lookback periods.

    Pure function — no infrastructure deps.  All computation is numpy-based.
    """

    def __init__(self, spec: FeatureSpec | None = None) -> None:
        self._spec = spec or FeatureSpec()

    @property
    def spec(self) -> FeatureSpec:
        return self._spec

    def expand(self, ohlcv: dict[str, np.ndarray]) -> np.ndarray:
        """Compute features for all (feature, timeframe, period) combos.

        Args:
            ohlcv: Maps timeframe name -> (N, 5) array [open, high, low, close, vol].

        Returns:
            (N_rows, total_features) ndarray.  N_rows comes from the first
            timeframe listed in ``spec.timeframes`` that is present in *ohlcv*,
            falling back to 1 if none present.
        """
        spec = self._spec

        # Determine output row count from the highest-resolution available TF
        n_rows = 1
        for tf in spec.timeframes:
            if tf in ohlcv:
                n_rows = ohlcv[tf].shape[0]
                break

        result = np.full((n_rows, spec.total_features), np.nan, dtype=np.float64)
        col = 0

        for feat_name in spec.base_features:
            compute_fn = _FEATURE_REGISTRY.get(feat_name)
            for tf in spec.timeframes:
                for period in spec.lookback_periods:
                    if tf not in ohlcv or compute_fn is None:
                        col += 1
                        continue

                    arr = ohlcv[tf]
                    opens = arr[:, 0].astype(np.float64)
                    highs = arr[:, 1].astype(np.float64)
                    lows = arr[:, 2].astype(np.float64)
                    closes = arr[:, 3].astype(np.float64)
                    volumes = arr[:, 4].astype(np.float64)

                    vals = compute_fn(opens, highs, lows, closes, volumes, period)

                    # Align: if vals has fewer rows than n_rows, right-align
                    if len(vals) >= n_rows:
                        result[:, col] = vals[-n_rows:]
                    else:
                        result[n_rows - len(vals) :, col] = vals

                    col += 1

        return result

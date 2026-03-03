"""Hurst exponent via Rescaled Range (R/S) analysis.

Pure math module. ZERO infrastructure imports (QCLAW Logic layer).

The Hurst exponent H characterises a time series:
    H > 0.5  ->  persistent / trending (momentum)
    H ~ 0.5  ->  random walk (geometric Brownian motion)
    H < 0.5  ->  anti-persistent / mean-reverting

Algorithm (R/S analysis):
    For each lag k in [2, max_lag]:
        Split the price series into non-overlapping blocks of size k.
        For each block:
            Compute mean of the block.
            Compute cumulative deviations from the mean.
            R = max(cumdev) - min(cumdev)  (rescaled range)
            S = std(block)                 (standard deviation)
            if S > 0: RS = R / S
        Average RS values across blocks for this lag.
        Store (log(k), log(avg_rs)).
    H = slope of OLS regression of log(avg_rs) on log(k).
"""
from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

__all__ = ["compute_hurst"]

_DEFAULT_HURST = 0.5


def compute_hurst(prices: NDArray[np.floating], max_lag: int = 20) -> float:
    """Compute the Hurst exponent of a price series using R/S analysis.

    Internally converts prices to log-returns before applying R/S.  Raw
    price levels are non-stationary and bias H upward; working on returns
    gives the correct persistence/anti-persistence characterisation.

    Args:
        prices: 1-D numpy array of prices.  Must have positive values (for
            log-returns).
        max_lag: Maximum block size for the R/S computation.  Automatically
            reduced to ``len(returns) // 2`` when the series is too short.

    Returns:
        Hurst exponent clamped to [0.0, 1.0].  Returns 0.5 (random walk
        assumption) when the input has fewer than 4 observations.
    """
    n = len(prices)
    if n < 4:
        return _DEFAULT_HURST

    # Convert to log-returns (requires positive prices)
    prices_f = np.asarray(prices, dtype=np.float64)
    # Guard against zero/negative prices
    if np.any(prices_f <= 0):
        # Fall back to simple differences for non-positive series
        returns = np.diff(prices_f)
    else:
        returns = np.diff(np.log(prices_f))

    nr = len(returns)
    if nr < 4:
        return _DEFAULT_HURST

    # Auto-reduce max_lag for short series
    effective_max_lag = min(max_lag, nr // 2)
    if effective_max_lag < 2:
        return _DEFAULT_HURST

    log_lags: list[float] = []
    log_rs: list[float] = []

    for lag in range(2, effective_max_lag + 1):
        rs_values = _rs_for_lag(returns, lag, nr)
        if not rs_values:
            continue
        avg_rs = sum(rs_values) / len(rs_values)
        if avg_rs > 0.0:
            log_lags.append(np.log(lag))
            log_rs.append(np.log(avg_rs))

    if len(log_lags) < 2:
        return _DEFAULT_HURST

    slope = _ols_slope(np.array(log_lags), np.array(log_rs))

    # Clamp to [0, 1]
    return float(max(0.0, min(1.0, slope)))


def _rs_for_lag(
    prices: NDArray[np.floating], lag: int, n: int,
) -> list[float]:
    """Compute R/S values for all non-overlapping blocks of size *lag*."""
    num_blocks = n // lag
    rs_values: list[float] = []

    for b in range(num_blocks):
        start = b * lag
        end = start + lag
        block = prices[start:end]

        mean = np.mean(block)
        deviations = block - mean
        cumdev = np.cumsum(deviations)

        r = float(np.max(cumdev) - np.min(cumdev))
        s = float(np.std(block, ddof=0))

        if s > 0.0:
            rs_values.append(r / s)

    return rs_values


def _ols_slope(x: NDArray[np.floating], y: NDArray[np.floating]) -> float:
    """Ordinary least-squares slope (simple linear regression)."""
    x_mean = np.mean(x)
    y_mean = np.mean(y)
    ss_xy = np.sum((x - x_mean) * (y - y_mean))
    ss_xx = np.sum((x - x_mean) ** 2)
    if ss_xx == 0.0:
        return _DEFAULT_HURST
    return float(ss_xy / ss_xx)

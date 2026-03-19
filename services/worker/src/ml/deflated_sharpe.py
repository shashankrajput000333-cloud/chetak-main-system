"""Deflated Sharpe Ratio — corrects for non-normality + multiple testing.

DSR adjusts the observed Sharpe ratio for:
  - Skewness and kurtosis of return distribution (non-normal penalty)
  - Number of independent trials/configurations tested (multiple testing bias)

Based on Bailey & Lopez de Prado (2014): "The Deflated Sharpe Ratio".

QCLAW: Q-Logic layer — pure math (numpy + scipy.stats).
"""
from __future__ import annotations

import math

import numpy as np


def deflated_sharpe_ratio(
    returns: np.ndarray,
    n_trials: int = 1,
    risk_free: float = 0.0,
    annualization: float = 252.0,
) -> float:
    """Compute the Deflated Sharpe Ratio.

    Parameters
    ----------
    returns:
        Array of period returns (e.g., daily).
    n_trials:
        Number of independent strategy/configuration trials tested.
        Higher = more deflation (multiple testing penalty).
    risk_free:
        Risk-free rate per period (default 0).
    annualization:
        Annualization factor (252 for daily, 12 for monthly).

    Returns
    -------
    DSR value. Higher = more likely the Sharpe is genuine.
    Values > 0.95 are strong; < 0.5 are suspect.
    """
    n = len(returns)
    if n < 30:
        return 0.0

    excess = returns - risk_free
    mean_r = float(np.mean(excess))
    std_r = float(np.std(excess, ddof=1))
    if std_r == 0:
        return 0.0

    # Observed Sharpe (annualized)
    sr_obs = (mean_r / std_r) * math.sqrt(annualization)

    # Higher moments
    skew = float(_skewness(excess))
    kurt = float(_kurtosis(excess))  # Excess kurtosis

    # Standard error of Sharpe ratio (Lo 2002, adjusted for non-normality)
    var_sr = (1.0 - skew * sr_obs + (kurt - 1.0) / 4.0 * sr_obs**2) / (n - 1)
    if var_sr <= 0:
        return 0.0
    sr_std = math.sqrt(var_sr)

    # Expected maximum Sharpe under multiple testing (Euler-Mascheroni)
    if n_trials <= 1:
        sr_expected_max = 0.0
    else:
        # E[max(SR)] ≈ sqrt(2 * ln(n_trials)) - (γ + ln(2 * ln(n_trials))) / (2 * sqrt(2 * ln(n_trials)))
        v = math.log(n_trials)
        if v > 0:
            sqrt_2v = math.sqrt(2.0 * v)
            euler_gamma = 0.5772156649
            sr_expected_max = sqrt_2v - (euler_gamma + math.log(2.0 * v)) / (2.0 * sqrt_2v)
        else:
            sr_expected_max = 0.0

    # DSR = P(SR > SR_expected_max) using normal CDF
    z = (sr_obs - sr_expected_max) / sr_std
    dsr = _norm_cdf(z)

    return float(dsr)


def sharpe_ratio(
    returns: np.ndarray,
    risk_free: float = 0.0,
    annualization: float = 252.0,
) -> float:
    """Compute annualized Sharpe ratio."""
    excess = returns - risk_free
    mean_r = float(np.mean(excess))
    std_r = float(np.std(excess, ddof=1))
    if std_r == 0:
        return 0.0
    return float((mean_r / std_r) * math.sqrt(annualization))


def _skewness(x: np.ndarray) -> float:
    """Sample skewness."""
    n = len(x)
    if n < 3:
        return 0.0
    m = np.mean(x)
    s = np.std(x, ddof=1)
    if s == 0:
        return 0.0
    return float(np.mean(((x - m) / s) ** 3) * n / ((n - 1) * (n - 2) / n))


def _kurtosis(x: np.ndarray) -> float:
    """Excess kurtosis (Fisher definition, 0 for normal)."""
    n = len(x)
    if n < 4:
        return 0.0
    m = np.mean(x)
    s = np.std(x, ddof=1)
    if s == 0:
        return 0.0
    return float(np.mean(((x - m) / s) ** 4) - 3.0)


def _norm_cdf(z: float) -> float:
    """Standard normal CDF approximation (Abramowitz & Stegun)."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))

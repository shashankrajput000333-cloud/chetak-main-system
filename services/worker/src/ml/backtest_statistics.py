"""Advanced backtest statistical tests -- PBO and MinBTL.

Probability of Backtest Overfitting (PBO):
    Bailey, Borwein, Lopez de Prado & Zhu (2017).
    Uses Combinatorial Symmetric Cross-Validation (CSCV) to estimate
    the probability that an in-sample-optimal strategy underperforms
    the median out-of-sample.

Minimum Backtest Length (MinBTL):
    Bailey & Lopez de Prado (2012).
    Computes the minimum number of observations (in years) needed for
    a Sharpe ratio to be statistically significant after correcting for
    skewness and kurtosis.

QCLAW: Q-Logic layer -- pure math (numpy only, zero infra imports).
"""
from __future__ import annotations

import logging
import math
from itertools import combinations

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Normal CDF lookup (no scipy dependency)
# ---------------------------------------------------------------------------

_Z_LOOKUP: dict[float, float] = {
    0.80: 0.842,
    0.85: 1.036,
    0.90: 1.282,
    0.95: 1.645,
    0.975: 1.960,
    0.99: 2.326,
    0.995: 2.576,
    0.999: 3.090,
}


def _norm_cdf(z: float) -> float:
    """Standard normal CDF approximation (Abramowitz & Stegun)."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _z_score(confidence: float) -> float:
    """Lookup z-score for a given confidence level.

    Falls back to the Abramowitz & Stegun inverse approximation for
    confidence levels not in the lookup table.
    """
    if confidence in _Z_LOOKUP:
        return _Z_LOOKUP[confidence]
    # Rational approximation of the inverse normal CDF (Beasley-Springer-Moro)
    # Accurate to ~1e-6 for p in (0.5, 1).
    if confidence <= 0.5:
        return 0.0
    p = confidence
    t = math.sqrt(-2.0 * math.log(1.0 - p))
    # Coefficients from Abramowitz & Stegun 26.2.23
    c0, c1, c2 = 2.515517, 0.802853, 0.010328
    d1, d2, d3 = 1.432788, 0.189269, 0.001308
    return t - (c0 + c1 * t + c2 * t * t) / (1.0 + d1 * t + d2 * t * t + d3 * t * t * t)


# ---------------------------------------------------------------------------
# Probability of Backtest Overfitting (PBO) via CSCV
# ---------------------------------------------------------------------------


def probability_of_backtest_overfitting(
    returns_matrix: np.ndarray,
    n_splits: int = 10,
) -> float:
    """Combinatorial Symmetric Cross-Validation (CSCV) for PBO.

    The CSCV procedure:
    1. Partition the *time axis* (columns) into ``n_splits`` equal groups.
    2. For each C(n_splits, n_splits/2) combination, split groups into
       IS (in-sample) and OOS (out-of-sample) halves.
    3. Find the trial (row) with the highest IS Sharpe ratio.
    4. Check if that same trial's OOS Sharpe is below the median OOS Sharpe.
    5. PBO = fraction of combinations where the IS-optimal trial
       underperforms the OOS median.

    Parameters
    ----------
    returns_matrix :
        Shape ``(n_trials, n_periods)`` -- returns for each parameter
        combination (trial) across time periods.  Each row is a different
        strategy configuration; columns are time-ordered returns.
    n_splits :
        Number of column groups for CSCV.  Must be even.  Default 10.

    Returns
    -------
    PBO in [0, 1].  PBO < 0.5 = likely real signal.  PBO >= 0.5 = likely overfit.
    """
    if returns_matrix.ndim != 2:
        raise ValueError(f"returns_matrix must be 2D, got {returns_matrix.ndim}D")

    n_trials, n_periods = returns_matrix.shape

    if n_trials < 2:
        logger.warning("PBO requires >= 2 trials, got %d. Returning 1.0 (overfit).", n_trials)
        return 1.0

    if n_periods < n_splits:
        logger.warning(
            "PBO: n_periods (%d) < n_splits (%d). Reducing n_splits to %d.",
            n_periods,
            n_splits,
            max(n_periods // 2 * 2, 2),
        )
        n_splits = max(n_periods // 2 * 2, 2)

    # Ensure n_splits is even
    if n_splits % 2 != 0:
        n_splits -= 1
    if n_splits < 2:
        return 0.5  # Cannot evaluate, return agnostic

    half = n_splits // 2

    # Partition columns into n_splits groups
    group_size = n_periods // n_splits
    if group_size < 1:
        return 0.5

    # Build group indices (trim trailing columns that don't fit evenly)
    groups: list[np.ndarray] = []
    for g in range(n_splits):
        start = g * group_size
        end = start + group_size
        groups.append(np.arange(start, end))

    # Enumerate all C(n_splits, half) combinations
    group_indices = list(range(n_splits))

    # Cap combinations to prevent combinatorial explosion.
    # C(16, 8) = 12870, C(20, 10) = 184756.  For n_splits > 16, sample.
    all_combos = list(combinations(group_indices, half))
    max_combos = 5000
    if len(all_combos) > max_combos:
        rng = np.random.default_rng(42)
        selected = rng.choice(len(all_combos), size=max_combos, replace=False)
        all_combos = [all_combos[i] for i in selected]

    n_overfit = 0
    n_evaluated = 0

    for is_groups in all_combos:
        oos_groups = tuple(g for g in group_indices if g not in is_groups)

        # Build IS and OOS column masks
        is_cols = np.concatenate([groups[g] for g in is_groups])
        oos_cols = np.concatenate([groups[g] for g in oos_groups])

        # Compute IS Sharpe for each trial
        is_returns = returns_matrix[:, is_cols]
        is_mean = np.mean(is_returns, axis=1)
        is_std = np.std(is_returns, axis=1, ddof=1)
        # Avoid division by zero
        is_std = np.where(is_std < 1e-12, 1e-12, is_std)
        is_sharpe = is_mean / is_std

        # Find IS-optimal trial
        best_is_idx = int(np.argmax(is_sharpe))

        # Compute OOS Sharpe for each trial
        oos_returns = returns_matrix[:, oos_cols]
        oos_mean = np.mean(oos_returns, axis=1)
        oos_std = np.std(oos_returns, axis=1, ddof=1)
        oos_std = np.where(oos_std < 1e-12, 1e-12, oos_std)
        oos_sharpe = oos_mean / oos_std

        # Check if IS-optimal trial's OOS Sharpe < median OOS Sharpe
        oos_median = float(np.median(oos_sharpe))
        if oos_sharpe[best_is_idx] < oos_median:
            n_overfit += 1
        n_evaluated += 1

    if n_evaluated == 0:
        return 0.5

    pbo = n_overfit / n_evaluated
    logger.info(
        "PBO: %d/%d combinations showed overfit (PBO=%.3f)",
        n_overfit,
        n_evaluated,
        pbo,
    )
    return round(pbo, 4)


# ---------------------------------------------------------------------------
# Minimum Backtest Length (MinBTL)
# ---------------------------------------------------------------------------


def minimum_backtest_length(
    sharpe: float,
    skewness: float = 0.0,
    kurtosis: float = 3.0,
    confidence: float = 0.95,
) -> float:
    """Minimum Backtest Length for statistical significance.

    Bailey & Lopez de Prado (2012): "The Sharpe Ratio Efficient Frontier".

    The formula adjusts the standard z-test for the Sharpe ratio by
    accounting for non-normal return distributions (skewness and kurtosis).

    Parameters
    ----------
    sharpe :
        Observed annualized Sharpe ratio.
    skewness :
        Skewness of the return distribution (0 for normal).
    kurtosis :
        Kurtosis of the return distribution (3 for normal = excess kurtosis 0).
    confidence :
        Confidence level (e.g. 0.95 for 95%).

    Returns
    -------
    Minimum years of data needed for the observed Sharpe to be statistically
    significant at the given confidence level.  Returns ``inf`` when the
    Sharpe is effectively zero.

    Notes
    -----
    Formula (in trading days):

        MinBTL = [1 + (1 - gamma3) * SR + (gamma4 - 1)/4 * SR^2] * z_alpha^2 / SR^2

    where gamma3 = skewness, gamma4 = kurtosis, SR = annualized Sharpe.
    Convert trading days to years by dividing by 252.
    """
    if abs(sharpe) < 1e-10:
        return float("inf")

    z_alpha = _z_score(confidence)

    # MinBTL formula (trading days)
    # Note: kurtosis here is the "full" kurtosis (3 for normal, not excess)
    gamma3 = skewness
    gamma4 = kurtosis

    sr_sq = sharpe * sharpe

    # Variance of the Sharpe ratio estimator under non-normality
    numerator = 1.0 + (1.0 - gamma3) * sharpe + (gamma4 - 1.0) / 4.0 * sr_sq
    denominator = sr_sq

    min_btl_days = numerator * (z_alpha * z_alpha) / denominator

    # Convert to years (252 trading days)
    min_btl_years = min_btl_days / 252.0

    return max(round(min_btl_years, 4), 0.0)


# ---------------------------------------------------------------------------
# Batch statistics summary
# ---------------------------------------------------------------------------


def compute_backtest_statistics(
    equity_curves: dict[str, list[float]],
    n_splits: int = 10,
    confidence: float = 0.95,
) -> dict[str, float | dict]:
    """Compute PBO and MinBTL from a batch of equity curves.

    Parameters
    ----------
    equity_curves :
        Mapping of ``trial_label -> equity_values``.  Each entry is one
        strategy parameter configuration's equity curve.
    n_splits :
        Number of CSCV splits for PBO.
    confidence :
        Confidence level for MinBTL.

    Returns
    -------
    Dictionary with:
        - ``pbo``: Probability of Backtest Overfitting
        - ``min_btl_years``: MinBTL for the best trial
        - ``best_trial``: label of the best-performing trial
        - ``best_sharpe``: annualized Sharpe of the best trial
        - ``per_trial``: per-trial MinBTL values
    """
    if not equity_curves or len(equity_curves) < 2:
        return {
            "pbo": 1.0 if not equity_curves else 0.5,
            "min_btl_years": float("inf"),
            "best_trial": "",
            "best_sharpe": 0.0,
            "per_trial": {},
        }

    labels = list(equity_curves.keys())
    # Convert equity curves to return matrices
    returns_rows: list[np.ndarray] = []
    min_len = min(len(v) for v in equity_curves.values())

    for label in labels:
        eq = np.array(equity_curves[label][:min_len], dtype=np.float64)
        if len(eq) < 2:
            returns_rows.append(np.zeros(max(min_len - 1, 1)))
            continue
        # Compute period returns
        rets = np.diff(eq) / np.where(eq[:-1] != 0, eq[:-1], 1.0)
        returns_rows.append(rets)

    returns_matrix = np.array(returns_rows)  # (n_trials, n_periods-1)

    # PBO
    pbo = probability_of_backtest_overfitting(returns_matrix, n_splits=n_splits)

    # Per-trial Sharpe and MinBTL
    per_trial: dict[str, dict[str, float]] = {}
    best_sharpe = -float("inf")
    best_label = labels[0]

    for i, label in enumerate(labels):
        rets = returns_matrix[i]
        n = len(rets)
        if n < 2:
            per_trial[label] = {"sharpe": 0.0, "min_btl_years": float("inf")}
            continue

        mean_r = float(np.mean(rets))
        std_r = float(np.std(rets, ddof=1))
        if std_r < 1e-12:
            per_trial[label] = {"sharpe": 0.0, "min_btl_years": float("inf")}
            continue

        sr = (mean_r / std_r) * math.sqrt(252)

        # Higher moments
        centered = (rets - mean_r) / std_r
        skew = float(np.mean(centered**3))
        kurt = float(np.mean(centered**4))  # Full kurtosis (3 for normal)

        mbtl = minimum_backtest_length(sr, skewness=skew, kurtosis=kurt, confidence=confidence)

        per_trial[label] = {"sharpe": round(sr, 4), "min_btl_years": mbtl}

        if sr > best_sharpe:
            best_sharpe = sr
            best_label = label

    best_mbtl = per_trial.get(best_label, {}).get("min_btl_years", float("inf"))

    return {
        "pbo": pbo,
        "min_btl_years": best_mbtl,
        "best_trial": best_label,
        "best_sharpe": round(best_sharpe, 4),
        "per_trial": per_trial,
    }

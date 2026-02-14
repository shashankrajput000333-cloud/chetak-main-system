"""PSI-based drift detection utilities.

Source: AI_ML_ARCHITECTURE.md Section 11
"""

from __future__ import annotations

import numpy as np

from chetak_features.registry import CORE_FEATURES

# PSI thresholds
PSI_NORMAL = 0.10
PSI_WARNING = 0.20
PSI_MODERATE = 0.25


def compute_psi(
    reference: np.ndarray,
    current: np.ndarray,
    n_bins: int = 10,
) -> float:
    """Population Stability Index between reference and current distributions.

    Args:
        reference: Reference feature values (training distribution).
        current: Current feature values (production distribution).
        n_bins: Number of quantile bins.

    Returns:
        PSI score. < 0.10 = normal, 0.10-0.20 = warning, > 0.25 = critical.
    """
    if len(reference) < n_bins or len(current) < n_bins:
        return 0.0

    # Use reference quantiles as bin edges
    breakpoints = np.percentile(
        reference,
        np.linspace(0, 100, n_bins + 1),
    )
    breakpoints[0] = -np.inf
    breakpoints[-1] = np.inf

    ref_counts = np.histogram(reference, bins=breakpoints)[0]
    cur_counts = np.histogram(current, bins=breakpoints)[0]

    # Normalize to proportions (clip to avoid log(0))
    eps = 1e-6
    ref_pct = np.clip(ref_counts / ref_counts.sum(), eps, None)
    cur_pct = np.clip(cur_counts / cur_counts.sum(), eps, None)

    psi = float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))
    return psi


def classify_psi(psi: float) -> str:
    """Classify PSI score into severity level.

    Returns: "normal", "warning", "moderate", or "critical".
    """
    if psi < PSI_NORMAL:
        return "normal"
    if psi < PSI_WARNING:
        return "warning"
    if psi < PSI_MODERATE:
        return "moderate"
    return "critical"


def check_all_features(
    reference_matrix: np.ndarray,
    current_matrix: np.ndarray,
    n_bins: int = 10,
) -> dict[str, float]:
    """Check PSI drift for all core features.

    Args:
        reference_matrix: (n_ref, n_features) training data.
        current_matrix: (n_cur, n_features) current data.
        n_bins: Number of quantile bins.

    Returns:
        Dict mapping feature name -> PSI score.
    """
    n_features = min(reference_matrix.shape[1], current_matrix.shape[1], len(CORE_FEATURES))
    result: dict[str, float] = {}

    for i in range(n_features):
        ref_col = reference_matrix[:, i]
        cur_col = current_matrix[:, i]

        # Skip if all NaN
        ref_valid = ref_col[~np.isnan(ref_col)]
        cur_valid = cur_col[~np.isnan(cur_col)]

        if len(ref_valid) < n_bins or len(cur_valid) < n_bins:
            result[CORE_FEATURES[i].name] = 0.0
            continue

        result[CORE_FEATURES[i].name] = compute_psi(ref_valid, cur_valid, n_bins)

    return result

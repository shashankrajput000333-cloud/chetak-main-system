"""Feature stability tracking via SHAP rank correlation.

Measures how stable the feature importance rankings are across
successive retraining cycles. Unstable rankings suggest the model
is fitting noise rather than persistent patterns.

Uses Spearman rank correlation between consecutive SHAP importance
snapshots. High stability (>0.8) = consistent feature use.
Low stability (<0.5) = model is unreliable.

QCLAW: Q-Logic layer — pure math (numpy only).
"""
from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)


def compute_feature_stability(
    shap_history: list[dict[str, float]],
) -> float:
    """Compute feature rank stability from SHAP importance history.

    Parameters
    ----------
    shap_history:
        List of dicts, each mapping feature_name → SHAP importance value.
        Ordered chronologically (oldest first).

    Returns
    -------
    Stability score in [0, 1]. Average pairwise Spearman rank correlation
    between consecutive snapshots.
    """
    if len(shap_history) < 2:
        return 1.0  # Can't measure stability with < 2 snapshots

    # Get consistent feature set across all snapshots
    all_features = set()
    for snapshot in shap_history:
        all_features.update(snapshot.keys())
    feature_list = sorted(all_features)

    if len(feature_list) < 2:
        return 1.0

    # Convert to rank matrices
    rank_matrices = []
    for snapshot in shap_history:
        values = np.array([abs(snapshot.get(f, 0.0)) for f in feature_list])
        ranks = _rank_array(values)
        rank_matrices.append(ranks)

    # Compute pairwise Spearman correlation between consecutive snapshots
    correlations = []
    for i in range(1, len(rank_matrices)):
        corr = _spearman_corr(rank_matrices[i - 1], rank_matrices[i])
        correlations.append(corr)

    return float(np.mean(correlations))


def detect_unstable_features(
    shap_history: list[dict[str, float]],
    stability_threshold: float = 0.3,
) -> list[str]:
    """Find features whose importance rank varies wildly across cycles.

    Returns feature names with per-feature rank variance above threshold.
    """
    if len(shap_history) < 2:
        return []

    all_features = set()
    for snapshot in shap_history:
        all_features.update(snapshot.keys())
    feature_list = sorted(all_features)

    # Collect ranks per feature across snapshots
    feature_ranks: dict[str, list[float]] = {f: [] for f in feature_list}
    for snapshot in shap_history:
        values = np.array([abs(snapshot.get(f, 0.0)) for f in feature_list])
        ranks = _rank_array(values)
        for j, f in enumerate(feature_list):
            feature_ranks[f].append(ranks[j])

    # Features with high rank variance (normalized by feature count)
    n_features = len(feature_list)
    unstable = []
    for f, ranks in feature_ranks.items():
        if len(ranks) < 2:
            continue
        rank_std = float(np.std(ranks)) / max(n_features, 1)
        if rank_std > stability_threshold:
            unstable.append(f)

    return unstable


def _rank_array(values: np.ndarray) -> np.ndarray:
    """Compute ranks (1-based, ascending)."""
    order = np.argsort(np.argsort(-values))  # Descending rank
    return (order + 1).astype(np.float64)


def _spearman_corr(ranks_a: np.ndarray, ranks_b: np.ndarray) -> float:
    """Spearman rank correlation coefficient."""
    n = len(ranks_a)
    if n < 2:
        return 1.0
    d = ranks_a - ranks_b
    d_sq_sum = float(np.sum(d**2))
    rho = 1.0 - (6.0 * d_sq_sum) / (n * (n**2 - 1))
    return max(-1.0, min(1.0, rho))

"""Proper scoring rules for ML model evaluation.

Strictly proper scoring rules that incentivize honest probability
estimates. Replaces simple accuracy metric in model validation.

- Brier score: measures calibration (lower = better)
- Log loss: measures discrimination (lower = better)
- Calibration error (ECE): measures reliability (lower = better)
- Accuracy: included for backward compat (higher = better)

QCLAW: Q-Logic layer (pure numpy, no infra imports).
"""

from __future__ import annotations

import logging

import numpy as np

__all__ = ["brier_score", "calibration_error", "compute_all_scores", "log_loss_score"]

logger = logging.getLogger(__name__)


def brier_score(y_true: np.ndarray, y_proba: np.ndarray) -> float:
    """Multi-class Brier score (lower = better calibration).

    BS = (1/N) * sum_i sum_j (p_ij - o_ij)^2
    where p_ij is predicted probability and o_ij is one-hot true label.

    Score range: [0, 2]. Perfect predictions = 0.
    """
    one_hot = np.zeros_like(y_proba)
    one_hot[np.arange(len(y_true)), y_true.astype(int)] = 1.0
    return float(np.mean(np.sum((y_proba - one_hot) ** 2, axis=1)))


def log_loss_score(
    y_true: np.ndarray, y_proba: np.ndarray, eps: float = 1e-15
) -> float:
    """Multi-class log loss (lower = better discrimination).

    LL = -(1/N) * sum_i log(p_{i, y_i})
    Clipped to [eps, 1-eps] to avoid log(0).

    Score range: [0, +inf). Perfect predictions = 0.
    """
    y_proba_clipped = np.clip(y_proba, eps, 1.0 - eps)
    n = len(y_true)
    return float(
        -np.sum(np.log(y_proba_clipped[np.arange(n), y_true.astype(int)])) / n
    )


def calibration_error(
    y_true: np.ndarray, y_proba: np.ndarray, n_bins: int = 10
) -> float:
    """Expected Calibration Error -- ECE (lower = better reliability).

    Bins predictions by confidence, compares predicted vs actual accuracy.
    Weighted by bin count. Score range: [0, 1].
    """
    confidences = np.max(y_proba, axis=1)
    predictions = np.argmax(y_proba, axis=1)
    accuracies = (predictions == y_true).astype(float)

    bin_boundaries = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    n_total = len(y_true)

    for i in range(n_bins):
        in_bin = (confidences > bin_boundaries[i]) & (
            confidences <= bin_boundaries[i + 1]
        )
        bin_count = int(np.sum(in_bin))
        if bin_count > 0:
            bin_accuracy = float(np.mean(accuracies[in_bin]))
            bin_confidence = float(np.mean(confidences[in_bin]))
            ece += (bin_count / n_total) * abs(bin_accuracy - bin_confidence)

    return float(ece)


def compute_all_scores(
    y_true: np.ndarray, y_proba: np.ndarray
) -> dict[str, float]:
    """Compute all scoring metrics in one call.

    Returns dict with keys: brier_score, log_loss, calibration_error, accuracy.
    """
    predictions = np.argmax(y_proba, axis=1)
    accuracy = float(np.mean(predictions == y_true))
    return {
        "brier_score": brier_score(y_true, y_proba),
        "log_loss": log_loss_score(y_true, y_proba),
        "calibration_error": calibration_error(y_true, y_proba),
        "accuracy": accuracy,
    }

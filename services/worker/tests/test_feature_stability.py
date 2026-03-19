"""Tests for feature stability tracking.

QCLAW: Q-Logic layer test (pure math).
"""
from __future__ import annotations

import numpy as np


def test_stability_detects_feature_churn() -> None:
    """Random SHAP values each cycle = unstable."""
    from src.ml.feature_stability import compute_feature_stability

    rng = np.random.default_rng(42)
    shap_history = [
        {f"f_{i}": float(rng.random()) for i in range(50)}
        for _ in range(5)
    ]
    stability = compute_feature_stability(shap_history)
    assert stability < 0.5, f"Random features should show low stability, got {stability}"


def test_stability_high_for_consistent_model() -> None:
    """Same order, slight noise = stable."""
    from src.ml.feature_stability import compute_feature_stability

    rng = np.random.default_rng(42)
    base = {f"f_{i}": float(50 - i) for i in range(50)}
    shap_history = [
        {k: v + float(rng.standard_normal() * 0.1) for k, v in base.items()}
        for _ in range(5)
    ]
    stability = compute_feature_stability(shap_history)
    assert stability > 0.8, f"Consistent features should show high stability, got {stability}"


def test_stability_single_snapshot() -> None:
    """Single snapshot → stability = 1.0 (can't measure)."""
    from src.ml.feature_stability import compute_feature_stability

    shap_history = [{"f_0": 1.0, "f_1": 0.5}]
    assert compute_feature_stability(shap_history) == 1.0


def test_detect_unstable_features() -> None:
    """Should detect features with high rank variance."""
    from src.ml.feature_stability import detect_unstable_features

    rng = np.random.default_rng(42)
    # Feature "unstable" changes rank wildly; others are consistent
    history = []
    for _ in range(5):
        snapshot = {f"stable_{i}": float(10 - i) for i in range(5)}
        snapshot["unstable"] = float(rng.random() * 20)  # Wild jumps
        history.append(snapshot)

    unstable = detect_unstable_features(history, stability_threshold=0.2)
    assert "unstable" in unstable


def test_stability_empty_history() -> None:
    """Empty history → 1.0."""
    from src.ml.feature_stability import compute_feature_stability

    assert compute_feature_stability([]) == 1.0

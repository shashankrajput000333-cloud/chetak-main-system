"""Alpha verification output tests — report correctness.

Verifies regression detection, feature stability, and report structure.
"""
from __future__ import annotations

import numpy as np


def test_report_has_4_layers() -> None:
    """Report should cover baseline, multi_tf, cross_sectional, full_pyramid."""
    from src.ml.alpha_measurement import run_alpha_comparison

    rng = np.random.default_rng(42)
    returns = {
        "baseline": rng.standard_normal(100) * 0.01 + 0.0003,
        "multi_tf": rng.standard_normal(100) * 0.01 + 0.0003,
        "cross_sectional": rng.standard_normal(100) * 0.01 + 0.0003,
        "full_pyramid": rng.standard_normal(100) * 0.01 + 0.0003,
    }
    counts = {"baseline": 42, "multi_tf": 82, "cross_sectional": 92, "full_pyramid": 108}
    report = run_alpha_comparison(returns, counts)
    assert len(report.layers) == 4
    assert [l.name for l in report.layers] == ["baseline", "multi_tf", "cross_sectional", "full_pyramid"]


def test_report_detects_regression() -> None:
    """Layer 4 Sharpe < layer 3 by > 0.2 → regression_detected=True."""
    from src.ml.alpha_measurement import run_alpha_comparison

    rng = np.random.default_rng(42)
    returns = {
        "baseline": rng.standard_normal(252) * 0.01 + 0.0005,
        "multi_tf": rng.standard_normal(252) * 0.01 + 0.0005,
        "cross_sectional": rng.standard_normal(252) * 0.01 + 0.001,
        "full_pyramid": rng.standard_normal(252) * 0.01 - 0.001,  # Terrible
    }
    counts = {"baseline": 42, "multi_tf": 82, "cross_sectional": 92, "full_pyramid": 108}
    report = run_alpha_comparison(returns, counts)
    assert report.regression_detected


def test_report_no_false_regression() -> None:
    """Monotonically improving layers → no regression."""
    from src.ml.alpha_measurement import run_alpha_comparison

    rng = np.random.default_rng(42)
    base_ret = rng.standard_normal(252) * 0.01
    returns = {
        "baseline": base_ret + 0.0001,
        "multi_tf": base_ret + 0.0002,
        "cross_sectional": base_ret + 0.0003,
        "full_pyramid": base_ret + 0.0004,
    }
    counts = {"baseline": 42, "multi_tf": 82, "cross_sectional": 92, "full_pyramid": 108}
    report = run_alpha_comparison(returns, counts)
    assert not report.regression_detected


def test_feature_stability_high_for_consistent() -> None:
    """5 snapshots with same ranking → stability > 0.8."""
    from src.ml.feature_stability import compute_feature_stability

    rng = np.random.default_rng(42)
    base = {f"f_{i}": float(50 - i) for i in range(50)}
    history = [
        {k: v + float(rng.standard_normal() * 0.1) for k, v in base.items()}
        for _ in range(5)
    ]
    stability = compute_feature_stability(history)
    assert stability > 0.8


def test_feature_stability_low_for_random() -> None:
    """5 random snapshots → stability < 0.5."""
    from src.ml.feature_stability import compute_feature_stability

    rng = np.random.default_rng(42)
    history = [
        {f"f_{i}": float(rng.random()) for i in range(50)}
        for _ in range(5)
    ]
    stability = compute_feature_stability(history)
    assert stability < 0.5

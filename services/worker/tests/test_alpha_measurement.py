"""Tests for alpha measurement framework.

QCLAW: Q-Logic layer test (pure math).
"""
from __future__ import annotations

import numpy as np


def test_alpha_comparison_basic() -> None:
    """4-layer comparison should produce report with all layers."""
    from src.ml.alpha_measurement import run_alpha_comparison

    rng = np.random.default_rng(42)
    layer_returns = {
        "baseline": rng.standard_normal(252) * 0.01 + 0.0001,
        "multi_tf": rng.standard_normal(252) * 0.01 + 0.0002,
        "cross_sectional": rng.standard_normal(252) * 0.01 + 0.0003,
        "full_pyramid": rng.standard_normal(252) * 0.01 + 0.0004,
    }
    feature_counts = {
        "baseline": 42,
        "multi_tf": 82,
        "cross_sectional": 92,
        "full_pyramid": 108,
    }

    report = run_alpha_comparison(layer_returns, feature_counts)
    assert len(report.layers) == 4
    assert report.date != ""
    assert report.n_trials == 4


def test_regression_detection() -> None:
    """Should detect when a layer regresses by > 0.2 Sharpe."""
    from src.ml.alpha_measurement import run_alpha_comparison

    rng = np.random.default_rng(42)
    # Full pyramid significantly worse than cross_sectional
    layer_returns = {
        "baseline": rng.standard_normal(252) * 0.01 + 0.0005,
        "multi_tf": rng.standard_normal(252) * 0.01 + 0.0005,
        "cross_sectional": rng.standard_normal(252) * 0.01 + 0.001,
        "full_pyramid": rng.standard_normal(252) * 0.01 - 0.001,  # Bad!
    }
    feature_counts = {"baseline": 42, "multi_tf": 82, "cross_sectional": 92, "full_pyramid": 108}

    report = run_alpha_comparison(layer_returns, feature_counts)
    assert report.regression_detected


def test_report_text_generation() -> None:
    """Should generate markdown report."""
    from src.ml.alpha_measurement import generate_alpha_report_text, run_alpha_comparison

    rng = np.random.default_rng(42)
    layer_returns = {
        "baseline": rng.standard_normal(252) * 0.01 + 0.0003,
        "multi_tf": rng.standard_normal(252) * 0.01 + 0.0003,
        "cross_sectional": rng.standard_normal(252) * 0.01 + 0.0003,
        "full_pyramid": rng.standard_normal(252) * 0.01 + 0.0003,
    }
    feature_counts = {"baseline": 42, "multi_tf": 82, "cross_sectional": 92, "full_pyramid": 108}

    report = run_alpha_comparison(layer_returns, feature_counts)
    text = generate_alpha_report_text(report)
    assert "Alpha Pyramid Report" in text
    assert "baseline" in text
    assert "full_pyramid" in text


def test_handles_missing_layer() -> None:
    """Missing layer returns should not crash."""
    from src.ml.alpha_measurement import run_alpha_comparison

    report = run_alpha_comparison({}, {})
    assert len(report.layers) == 4
    assert all(layer.sharpe == 0.0 for layer in report.layers)

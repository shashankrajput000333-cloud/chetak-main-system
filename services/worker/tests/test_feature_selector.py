"""Tests for SHAP-based feature selection.

QCLAW: Q-Logic layer test (pure math, no infra imports).
"""
from __future__ import annotations


def test_feature_selector_drops_low_importance() -> None:
    """Features with |SHAP| < threshold should be dropped."""
    from src.ml.feature_selector import select_features_by_importance

    feature_names = ["feat_a", "feat_b", "feat_c", "feat_d"]
    importances = [0.15, 0.002, 0.0005, 0.08]  # feat_c below threshold

    selected = select_features_by_importance(
        feature_names, importances, threshold=0.001, min_features=1,
    )
    assert "feat_a" in selected
    assert "feat_b" in selected
    assert "feat_c" not in selected  # Dropped
    assert "feat_d" in selected


def test_feature_selector_keeps_minimum() -> None:
    """Even with aggressive threshold, keep at least min_features."""
    from src.ml.feature_selector import select_features_by_importance

    names = [f"f_{i}" for i in range(82)]
    importances = [0.0001] * 82  # All below threshold

    selected = select_features_by_importance(
        names, importances, threshold=0.01, min_features=20,
    )
    assert len(selected) == 20  # Keeps top 20 by importance


def test_feature_selector_returns_indices() -> None:
    """select_feature_indices returns integer mask for array slicing."""
    from src.ml.feature_selector import select_feature_indices

    feature_names = ["a", "b", "c", "d", "e"]
    importances = [0.1, 0.0001, 0.2, 0.0002, 0.05]

    indices = select_feature_indices(
        feature_names, importances, threshold=0.001, min_features=1,
    )
    assert 0 in indices  # a (0.1)
    assert 2 in indices  # c (0.2)
    assert 4 in indices  # e (0.05)
    assert 1 not in indices  # b (0.0001)
    assert 3 not in indices  # d (0.0002)


def test_feature_selector_handles_negative_shap() -> None:
    """Uses absolute value — negative SHAP should be kept if |val| > threshold."""
    from src.ml.feature_selector import select_features_by_importance

    names = ["pos", "neg_large", "neg_small"]
    importances = [0.1, -0.15, -0.0001]

    selected = select_features_by_importance(names, importances, threshold=0.001, min_features=1)
    assert "pos" in selected
    assert "neg_large" in selected
    assert "neg_small" not in selected


def test_feature_selector_preserves_order() -> None:
    """Selected features maintain original order."""
    from src.ml.feature_selector import select_features_by_importance

    names = ["z_feat", "a_feat", "m_feat"]
    importances = [0.1, 0.05, 0.2]

    selected = select_features_by_importance(names, importances, threshold=0.001)
    assert selected == ["z_feat", "a_feat", "m_feat"]


def test_feature_selector_empty_input() -> None:
    """Empty feature list returns empty."""
    from src.ml.feature_selector import select_features_by_importance

    selected = select_features_by_importance([], [], threshold=0.001)
    assert selected == []

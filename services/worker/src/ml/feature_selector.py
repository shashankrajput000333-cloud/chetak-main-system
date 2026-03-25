"""SHAP-based feature selection — prunes low-importance features.

After training, compute SHAP importance per feature and drop those
with |mean_SHAP| below a threshold. Keeps at least ``min_features``
by selecting the top-N by absolute importance.

Used as a post-training step in the training pipeline. The selected
feature mask is stored with the model artifact so inference uses the
same subset.

QCLAW: Q-Logic layer — pure math, no infrastructure imports.
"""
from __future__ import annotations


def select_features_by_importance(
    feature_names: list[str],
    importances: list[float],
    threshold: float = 0.001,
    min_features: int = 20,
) -> list[str]:
    """Select features with |importance| >= threshold.

    Parameters
    ----------
    feature_names:
        Ordered list of feature names.
    importances:
        Corresponding importance values (e.g., mean |SHAP|).
    threshold:
        Minimum absolute importance to keep a feature.
    min_features:
        Floor — always keep at least this many features (top by importance).

    Returns
    -------
    List of selected feature names, preserving original order.
    """
    if not feature_names:
        return []

    abs_imp = [abs(v) for v in importances]

    # Select features above threshold
    above = [(name, imp) for name, imp in zip(feature_names, abs_imp, strict=False) if imp >= threshold]

    if len(above) >= min_features:
        # Preserve original order
        selected_set = {name for name, _ in above}
        return [n for n in feature_names if n in selected_set]

    # Not enough above threshold — take top min_features by importance
    ranked = sorted(
        zip(feature_names, abs_imp, strict=False), key=lambda x: x[1], reverse=True,
    )
    top_set = {name for name, _ in ranked[:min_features]}
    return [n for n in feature_names if n in top_set]


def select_feature_indices(
    feature_names: list[str],
    importances: list[float],
    threshold: float = 0.001,
    min_features: int = 20,
) -> list[int]:
    """Return indices of selected features (for array slicing).

    Same logic as ``select_features_by_importance`` but returns integer
    indices instead of names.
    """
    selected = set(select_features_by_importance(
        feature_names, importances, threshold, min_features,
    ))
    return [i for i, name in enumerate(feature_names) if name in selected]

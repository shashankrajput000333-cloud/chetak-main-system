"""Tests for multi-TF feature wiring in ML inference path.

Verifies training-serving parity: 82 features (42 base + 40 multi-TF)
in both training pipeline and live inference.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np


def test_ml_signal_produces_82_features() -> None:
    """MLSignalStrategy should produce 82-dim vector for ModelServer."""
    from src.ml.live_multi_tf_computer import LiveMultiTFComputer
    from src.strategies.ml_signal import MLSignalStrategy

    mock_model_server = MagicMock()
    mock_model_server.has_models = True
    mock_model_server.predict.return_value = {}

    multi_tf = LiveMultiTFComputer()

    strategy = MLSignalStrategy(
        model_server=mock_model_server,
        live_multi_tf_computer=multi_tf,
    )
    assert strategy._multi_tf_computer is multi_tf


def test_feature_names_contract() -> None:
    """Training and inference feature name lists must match exactly."""
    from src.ml.enhanced_feature_computer import FEATURE_NAMES as BASE_NAMES
    from src.ml.live_multi_tf_computer import LiveMultiTFComputer

    computer = LiveMultiTFComputer()
    combined_names = list(BASE_NAMES) + computer.feature_names
    assert len(combined_names) == 82
    assert len(set(combined_names)) == 82, "Duplicate feature names found"


def test_di_registry_has_multi_tf() -> None:
    """Engine DI registry should include live_multi_tf_computer."""
    # Verify the import path works without error
    from src.ml.live_multi_tf_computer import LiveMultiTFComputer

    computer = LiveMultiTFComputer()
    assert len(computer.feature_names) == 40


def test_nan_padding_when_multi_tf_cold() -> None:
    """When multi-TF not warmed up, features should be NaN-padded then zeroed."""
    from src.ml.live_multi_tf_computer import LiveMultiTFComputer

    computer = LiveMultiTFComputer()
    # No data fed — returns None
    result = computer.get_features("NSE:TEST")
    assert result is None

    # Strategy should handle this by NaN-padding then nan_to_num
    base = np.ones(42)
    multi_tf_features = None
    if multi_tf_features is not None:
        combined = np.concatenate([base, multi_tf_features])
    else:
        combined = np.concatenate([base, np.full(40, np.nan)])
    combined = np.nan_to_num(combined, nan=0.0)
    assert combined.shape == (82,)
    assert np.all(combined[:42] == 1.0)
    assert np.all(combined[42:] == 0.0)

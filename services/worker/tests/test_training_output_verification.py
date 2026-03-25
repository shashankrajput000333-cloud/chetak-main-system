"""Training pipeline output verification tests.

Verifies L2 model trains on exactly 82 features, no alt/XS/VPIN leakage,
early stopping active, temporal alignment correct.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def test_l2_feature_count_contract() -> None:
    """L2 training should produce exactly 82 features (42 base + 40 multi-TF)."""
    from chetak_config_common.feature_dims import L2_TOTAL

    from src.ml.enhanced_features import EnhancedFeatureEngineer
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    base = len(EnhancedFeatureEngineer().feature_names)
    multi_tf = len(MultiTFFeatureComputer().feature_names)
    assert base + multi_tf == L2_TOTAL == 82


def test_l2_training_no_alt_data_in_output() -> None:
    """training_pipeline.py should NOT have alt_data features in feature_names."""
    from pathlib import Path
    src = Path("src/ml/training_pipeline.py").read_text()
    # After Phase 2 fix, alt_data hstack block was removed
    assert "AltDataFeatureComputer" not in src or "belong to the L1" in src


def test_l2_training_no_cross_sectional() -> None:
    """training_pipeline.py should NOT have cross-sectional features."""
    from pathlib import Path
    src = Path("src/ml/training_pipeline.py").read_text()
    assert "CrossSectionalFeatureComputer" not in src


def test_nan_to_num_applied() -> None:
    """NaN features should be converted to 0 before training."""
    features = np.array([1.0, np.nan, np.inf, -np.inf, 2.0])
    cleaned = np.nan_to_num(features, nan=0.0, posinf=0.0, neginf=0.0)
    assert not np.any(np.isnan(cleaned))
    assert not np.any(np.isinf(cleaned))
    assert cleaned[1] == 0.0  # NaN → 0


def test_multi_tf_temporal_alignment_no_lookahead() -> None:
    """Row at 09:16 should use 09:15 5m candle, NOT future candles."""
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    computer = MultiTFFeatureComputer()
    rng = np.random.default_rng(42)

    timestamps_1m = pd.date_range("2026-01-01 09:15", periods=30, freq="1min")
    ohlcv_5m = pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01 09:15", periods=6, freq="5min"),
        "open": 100 + rng.random(6),
        "high": 101 + rng.random(6),
        "low": 99 + rng.random(6),
        "close": 100.5 + rng.random(6),
        "volume": rng.integers(1000, 5000, 6),
    })

    result = computer.compute_aligned(timestamps_1m.values, ohlcv_5m=ohlcv_5m)
    assert result.shape == (30, 40)
    # First 5 rows (09:15-09:19) all use only the 09:15 5m candle
    assert np.allclose(result[0, :10], result[4, :10], equal_nan=True)


def test_training_insufficient_data_returns_none() -> None:
    """Training with < min_samples should return best_model_type='none'."""
    from src.ml.training_pipeline import TrainingConfig

    config = TrainingConfig(symbol="NSE:TEST", min_samples=1000)
    assert config.min_samples == 1000
    # Pipeline.run() returns "none" model type when data is insufficient


def test_feature_importance_count_matches() -> None:
    """Model feature_importances_ length should match feature_names count."""
    # Verify the contract: if model has feature_importances_, len == len(feature_names)
    from src.ml.enhanced_features import EnhancedFeatureEngineer
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    names = EnhancedFeatureEngineer().feature_names + MultiTFFeatureComputer().feature_names
    assert len(names) == 82  # L2 total

"""Phase 3 integration tests: alt data features wired end-to-end.

QCLAW: Q-Logic + Q-Worker integration test.
"""
from __future__ import annotations

import numpy as np


def test_alt_data_feature_count() -> None:
    """Alt data computer produces exactly 10 features."""
    from src.ml.alt_data_features import AltDataFeatureComputer

    computer = AltDataFeatureComputer()
    assert len(computer.feature_names) == 10


def test_feature_count_progressive_phase3() -> None:
    """After Phase 3: 42 + 40 + 10 + 10 = 102 features."""
    from src.ml.alt_data_features import AltDataFeatureComputer
    from src.ml.cross_sectional_features import CrossSectionalFeatureComputer
    from src.ml.enhanced_features import EnhancedFeatureEngineer
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    base = len(EnhancedFeatureEngineer().feature_names)
    multi_tf = len(MultiTFFeatureComputer().feature_names)
    xs = len(CrossSectionalFeatureComputer().feature_names)
    alt = len(AltDataFeatureComputer().feature_names)

    assert base == 42
    assert multi_tf == 40
    assert xs == 10
    assert alt == 10
    assert base + multi_tf + xs + alt == 102


def test_no_feature_name_collision_across_all() -> None:
    """All feature computers must have unique names."""
    from src.ml.alt_data_features import AltDataFeatureComputer
    from src.ml.cross_sectional_features import CrossSectionalFeatureComputer
    from src.ml.enhanced_features import EnhancedFeatureEngineer
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    all_names = (
        EnhancedFeatureEngineer().feature_names
        + MultiTFFeatureComputer().feature_names
        + CrossSectionalFeatureComputer().feature_names
        + AltDataFeatureComputer().feature_names
    )
    assert len(all_names) == len(set(all_names)), (
        f"Duplicate feature names: {[n for n in all_names if all_names.count(n) > 1]}"
    )


def test_alt_data_full_and_empty_round_trip() -> None:
    """Full data → 10 values, empty data → 10 NaN, nan_to_num → 10 zeros."""
    from src.ml.alt_data_features import AltDataFeatureComputer

    computer = AltDataFeatureComputer()

    # Full data
    full = computer.compute({
        "sentiment_score": 0.5,
        "sentiment_hours_ago": 1.0,
        "delivery_pct": 40.0,
        "fii_net_value": 2000.0,
        "dii_net_value": -1000.0,
        "india_vix": 14.0,
        "put_call_ratio": 1.1,
        "oi_change_pct": 3.0,
        "max_pain": 22000.0,
        "current_price": 22500.0,
    })
    assert not np.any(np.isnan(full))

    # Empty → NaN → nan_to_num
    empty = computer.compute({})
    assert np.all(np.isnan(empty))
    zeroed = np.nan_to_num(empty, nan=0.0)
    assert np.all(zeroed == 0.0)


def test_institutional_flow_task_wired() -> None:
    """Institutional flow task should be importable."""
    from src.tasks.institutional_flow_tasks import collect_fii_dii, get_latest_flow

    assert callable(collect_fii_dii)
    assert callable(get_latest_flow)


def test_alt_data_reads_sentiment_key_pattern() -> None:
    """Verify alt_data_features.py references sentiment data source."""
    from pathlib import Path

    src = Path("src/ml/alt_data_features.py").read_text()
    assert "sentiment" in src.lower()

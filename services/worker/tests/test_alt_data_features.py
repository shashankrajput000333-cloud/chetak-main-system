"""Tests for alternative data feature computation.

QCLAW: Q-Logic layer test (pure math, no infra imports).
"""
from __future__ import annotations

import numpy as np


class TestAltDataFeatureComputer:
    def test_compute_full_data(self) -> None:
        """With all data present, returns 10 non-NaN features."""
        from src.ml.alt_data_features import AltDataFeatureComputer

        computer = AltDataFeatureComputer()
        data = {
            "sentiment_score": 0.7,
            "sentiment_hours_ago": 2.0,
            "delivery_pct": 45.0,
            "fii_net_value": 3500.0,
            "dii_net_value": -1200.0,
            "india_vix": 15.5,
            "put_call_ratio": 1.2,
            "oi_change_pct": 5.3,
            "max_pain": 22500.0,
            "current_price": 22800.0,
        }
        result = computer.compute(data)
        assert result.shape == (10,)
        assert not np.any(np.isnan(result))

    def test_compute_empty_data(self) -> None:
        """With no data, returns all NaN."""
        from src.ml.alt_data_features import AltDataFeatureComputer

        computer = AltDataFeatureComputer()
        result = computer.compute({})
        assert result.shape == (10,)
        assert np.all(np.isnan(result))

    def test_feature_names_count(self) -> None:
        from src.ml.alt_data_features import AltDataFeatureComputer

        computer = AltDataFeatureComputer()
        assert len(computer.feature_names) == 10

    def test_sentiment_magnitude_is_absolute(self) -> None:
        """Magnitude should be |score|."""
        from src.ml.alt_data_features import AltDataFeatureComputer

        computer = AltDataFeatureComputer()
        result = computer.compute({"sentiment_score": -0.8})
        assert result[1] == 0.8  # magnitude = |−0.8|

    def test_fii_dii_normalized(self) -> None:
        """FII/DII values normalized by /1000."""
        from src.ml.alt_data_features import AltDataFeatureComputer

        computer = AltDataFeatureComputer()
        result = computer.compute({
            "fii_net_value": 5000.0,
            "dii_net_value": -2000.0,
        })
        assert result[4] == 5.0   # 5000/1000
        assert result[5] == -2.0  # -2000/1000

    def test_distance_to_max_pain(self) -> None:
        """Distance should be (price - max_pain) / price * 100."""
        from src.ml.alt_data_features import AltDataFeatureComputer

        computer = AltDataFeatureComputer()
        result = computer.compute({
            "max_pain": 22500.0,
            "current_price": 23000.0,
        })
        expected = (23000 - 22500) / 23000 * 100
        assert abs(result[9] - expected) < 0.01

    def test_hours_capped_at_48(self) -> None:
        """Hours since sentiment capped at 48."""
        from src.ml.alt_data_features import AltDataFeatureComputer

        computer = AltDataFeatureComputer()
        result = computer.compute({"sentiment_hours_ago": 100.0})
        assert result[2] == 48.0

    def test_compute_batch(self) -> None:
        """Batch computation for multiple symbols."""
        from src.ml.alt_data_features import AltDataFeatureComputer

        computer = AltDataFeatureComputer()
        batch = {
            "NSE:A": {"sentiment_score": 0.5, "india_vix": 15.0},
            "NSE:B": {"sentiment_score": -0.3, "india_vix": 20.0},
        }
        results = computer.compute_batch(batch)
        assert len(results) == 2
        assert results["NSE:A"].shape == (10,)
        assert results["NSE:B"][0] == -0.3  # sentiment_score

    def test_no_infrastructure_imports(self) -> None:
        """QCLAW: must be pure math."""
        import ast
        from pathlib import Path

        src = Path("src/ml/alt_data_features.py").read_text()
        tree = ast.parse(src)
        imports = [
            node.names[0].name for node in ast.walk(tree)
            if isinstance(node, ast.Import)
        ] + [
            node.module for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        ]
        forbidden = {"asyncpg", "redis", "aioredis", "aiokafka", "httpx"}
        assert not forbidden.intersection(imports)

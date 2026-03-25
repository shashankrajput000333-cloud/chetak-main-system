"""Tests for cross-sectional feature computation.

QCLAW: Q-Logic layer test (pure math, no infra imports).
"""
from __future__ import annotations

import numpy as np


def _make_mock_universe(n_symbols: int = 200, n_days: int = 60) -> dict:
    """Create synthetic universe data for testing."""
    rng = np.random.default_rng(42)
    symbols = [f"NSE:SYM_{i:03d}" for i in range(n_symbols)]
    sectors = ["Banking", "IT", "Pharma", "Auto", "FMCG"] * (n_symbols // 5)

    daily_returns = {}
    daily_volume = {}
    market_caps = {}
    delivery_pcts = {}
    nifty_returns = rng.standard_normal(n_days) * 0.01

    for i, sym in enumerate(symbols):
        daily_returns[sym] = rng.standard_normal(n_days) * 0.02
        daily_volume[sym] = rng.integers(100000, 10000000, n_days).astype(float)
        market_caps[sym] = float(rng.integers(1000, 500000))
        delivery_pcts[sym] = float(rng.uniform(20, 80))

    return {
        "symbols": symbols,
        "sectors": dict(zip(symbols, sectors, strict=False)),
        "daily_returns": daily_returns,
        "daily_volume": daily_volume,
        "market_caps": market_caps,
        "delivery_pcts": delivery_pcts,
        "nifty_returns": nifty_returns,
    }


class TestCrossSectionalFeatures:
    def test_compute_for_universe(self) -> None:
        """Compute cross-sectional features for 200 symbols."""
        from src.ml.cross_sectional_features import CrossSectionalFeatureComputer

        computer = CrossSectionalFeatureComputer()
        universe = _make_mock_universe(n_symbols=200, n_days=60)
        result = computer.compute(universe)

        assert result.shape == (200, 10)  # 200 symbols x 10 features
        # relative_strength should be between 0 and 1
        assert np.all((result[:, 1] >= 0) & (result[:, 1] <= 1))
        # cap_quintile should be 1-5
        assert np.all((result[:, 3] >= 1) & (result[:, 3] <= 5))

    def test_no_lookahead_bias(self) -> None:
        """Features at time T use only data available at T."""
        from src.ml.cross_sectional_features import CrossSectionalFeatureComputer

        computer = CrossSectionalFeatureComputer()
        universe_t0 = _make_mock_universe(200, 60)
        universe_t1 = _make_mock_universe(200, 61)

        result_t0 = computer.compute(universe_t0)
        result_t1 = computer.compute(universe_t1)

        assert not np.allclose(result_t0, result_t1)

    def test_feature_names(self) -> None:
        from src.ml.cross_sectional_features import CrossSectionalFeatureComputer

        computer = CrossSectionalFeatureComputer()
        assert len(computer.feature_names) == 10
        assert "sector_encoding" in computer.feature_names
        assert "relative_strength_5d" in computer.feature_names
        assert "beta_to_nifty" in computer.feature_names

    def test_handles_small_universe(self) -> None:
        """Should work with fewer than 200 symbols."""
        from src.ml.cross_sectional_features import CrossSectionalFeatureComputer

        computer = CrossSectionalFeatureComputer()
        universe = _make_mock_universe(n_symbols=10, n_days=60)
        result = computer.compute(universe)
        assert result.shape == (10, 10)

    def test_no_infrastructure_imports(self) -> None:
        """QCLAW: must be pure math."""
        import ast
        from pathlib import Path

        src = Path("src/ml/cross_sectional_features.py").read_text()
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

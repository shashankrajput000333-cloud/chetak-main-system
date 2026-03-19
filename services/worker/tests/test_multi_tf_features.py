"""Tests for multi-timeframe feature computation.

QCLAW: Q-Logic layer test (pure math, no infra imports).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


class TestMultiTFFeatureComputer:
    def _make_ohlcv(self, n: int = 100) -> pd.DataFrame:
        """Create synthetic OHLCV DataFrame."""
        rng = np.random.default_rng(42)
        close = 100 + np.cumsum(rng.standard_normal(n) * 0.5)
        return pd.DataFrame({
            "timestamp": pd.date_range("2026-01-01 09:15", periods=n, freq="1min"),
            "open": close - rng.random(n) * 0.3,
            "high": close + np.abs(rng.standard_normal(n) * 0.5),
            "low": close - np.abs(rng.standard_normal(n) * 0.5),
            "close": close,
            "volume": rng.integers(1000, 10000, n),
        })

    def test_compute_returns_correct_feature_count(self) -> None:
        """Multi-TF features should produce 40 features (10 per TF x 4 TFs)."""
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        ohlcv_5m = self._make_ohlcv(40)
        ohlcv_15m = self._make_ohlcv(14)
        ohlcv_1h = self._make_ohlcv(5)
        ohlcv_daily = self._make_ohlcv(5)

        result = computer.compute(
            ohlcv_5m=ohlcv_5m,
            ohlcv_15m=ohlcv_15m,
            ohlcv_1h=ohlcv_1h,
            ohlcv_daily=ohlcv_daily,
        )
        assert isinstance(result, np.ndarray)
        assert result.shape[0] == 40  # 10 features x 4 higher TFs

    def test_feature_names_match_count(self) -> None:
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        assert len(computer.feature_names) == 40
        # Verify naming convention: {indicator}_{timeframe}
        assert "rsi_14_5m" in computer.feature_names
        assert "ema_spread_1h" in computer.feature_names

    def test_handles_insufficient_data_gracefully(self) -> None:
        """With too few candles, returns NaN-filled array."""
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        ohlcv_5m = self._make_ohlcv(3)  # Too few (min is 20)
        result = computer.compute(ohlcv_5m=ohlcv_5m)
        assert result.shape[0] == 40
        assert np.all(np.isnan(result))

    def test_no_infrastructure_imports(self) -> None:
        """QCLAW: Multi-TF features must be pure math (Q-Logic)."""
        import ast
        from pathlib import Path

        src = Path("src/ml/multi_tf_features.py").read_text()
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

    def test_compute_aligned_shape(self) -> None:
        """compute_aligned should return (N, 40) matrix."""
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        timestamps_1m = pd.date_range("2026-01-01 09:15", periods=60, freq="1min")
        ohlcv_5m = self._make_ohlcv(12)
        ohlcv_5m["timestamp"] = pd.date_range(
            "2026-01-01 09:15", periods=12, freq="5min",
        )

        result = computer.compute_aligned(
            timestamps_1m.values, ohlcv_5m=ohlcv_5m,
        )
        assert result.shape == (60, 40)

    def test_compute_aligned_no_lookahead(self) -> None:
        """Earlier 1m rows should NOT see later higher-TF candle features."""
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        timestamps_1m = pd.date_range("2026-01-01 09:15", periods=60, freq="1min")
        ohlcv_5m = self._make_ohlcv(12)
        ohlcv_5m["timestamp"] = pd.date_range(
            "2026-01-01 09:15", periods=12, freq="5min",
        )

        result = computer.compute_aligned(
            timestamps_1m.values, ohlcv_5m=ohlcv_5m,
        )
        # First 5 rows all see only the 09:15 candle -> same features
        assert np.allclose(result[0, :10], result[4, :10], equal_nan=True)

    def test_compute_with_none_timeframes(self) -> None:
        """Should handle None timeframes by filling NaN."""
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        # Only provide 5m data, rest are None
        ohlcv_5m = self._make_ohlcv(40)
        result = computer.compute(ohlcv_5m=ohlcv_5m)
        assert result.shape[0] == 40
        # First 10 features (5m) should have values, rest should be NaN
        assert not np.all(np.isnan(result[:10]))
        assert np.all(np.isnan(result[10:]))  # 15m, 1h, daily all NaN

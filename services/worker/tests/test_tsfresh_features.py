"""Tests for tsfresh feature extraction integration."""
from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pandas as pd


class TestTsfreshFeatures:
    def _make_ohlcv(self, n: int = 100) -> pd.DataFrame:
        """Create synthetic OHLCV data."""
        np.random.seed(42)
        close = 100 + np.cumsum(np.random.randn(n) * 0.5)
        return pd.DataFrame({
            "timestamp": pd.date_range("2026-01-01", periods=n, freq="1min"),
            "open": close + np.random.randn(n) * 0.1,
            "high": close + abs(np.random.randn(n) * 0.5),
            "low": close - abs(np.random.randn(n) * 0.5),
            "close": close,
            "volume": np.random.randint(1000, 10000, n),
            "symbol": "NSE:RELIANCE",
        })

    def test_tsfresh_features_extracted(self):
        tsfresh = __import__("pytest").importorskip("tsfresh")  # noqa: F841
        from src.ml.feature_engineering import compute_tsfresh_features

        df = self._make_ohlcv(200)
        features = compute_tsfresh_features(df)
        assert isinstance(features, pd.DataFrame)
        assert len(features.columns) > 10  # At least 10 features
        assert not features.empty

    def test_tsfresh_feature_names_stable(self):
        from src.ml.feature_engineering import TSFRESH_FINANCIAL_PARAMS

        assert "autocorrelation" in TSFRESH_FINANCIAL_PARAMS
        assert "sample_entropy" in TSFRESH_FINANCIAL_PARAMS
        assert "kurtosis" in TSFRESH_FINANCIAL_PARAMS

    def test_tsfresh_handles_short_series(self):
        tsfresh = __import__("pytest").importorskip("tsfresh")  # noqa: F841
        from src.ml.feature_engineering import compute_tsfresh_features

        df = self._make_ohlcv(10)  # Very short series
        features = compute_tsfresh_features(df)
        # Should not crash, may have NaN features
        assert isinstance(features, pd.DataFrame)

    def test_combined_feature_count_with_tsfresh(self):
        tsfresh = __import__("pytest").importorskip("tsfresh")  # noqa: F841
        from src.ml.feature_engineering import OfflineFeatureEngineer

        eng = OfflineFeatureEngineer(use_tsfresh=True)
        candles = self._make_ohlcv(200).to_dict("records")
        matrix, valid = eng.compute_from_candles(candles)
        assert matrix is not None
        # Matrix width should exceed base indicator count
        assert matrix.shape[1] > eng._computer.size

    def test_without_tsfresh_fallback(self):
        """Verify compute_tsfresh_features returns empty DF when tsfresh missing."""
        with patch.dict("sys.modules", {"tsfresh": None}):
            # Force re-import to hit ImportError path
            from src.ml.feature_engineering import compute_tsfresh_features
            df = self._make_ohlcv(100)
            features = compute_tsfresh_features(df)
            assert isinstance(features, pd.DataFrame)
            assert features.empty

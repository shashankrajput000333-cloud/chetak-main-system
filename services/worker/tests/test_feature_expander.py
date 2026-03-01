"""Tests for FeatureExpander — multi-timeframe feature generation."""
from __future__ import annotations

import numpy as np

from src.ml.feature_expander import FeatureExpander, FeatureSpec


class TestFeatureSpec:
    def test_spec_defaults(self) -> None:
        spec = FeatureSpec()
        assert len(spec.timeframes) > 0
        assert len(spec.lookback_periods) > 0

    def test_total_features_calculation(self) -> None:
        spec = FeatureSpec(
            base_features=("rsi", "macd"),
            timeframes=("1m", "5m"),
            lookback_periods=(5, 10),
        )
        # 2 base x 2 timeframes x 2 periods = 8
        assert spec.total_features == 8

    def test_feature_names_generated(self) -> None:
        spec = FeatureSpec(
            base_features=("rsi",),
            timeframes=("1m",),
            lookback_periods=(14,),
        )
        names = spec.feature_names
        assert "rsi_1m_14" in names


class TestFeatureExpander:
    def test_expand_shape(self) -> None:
        """Output shape matches spec.total_features."""
        spec = FeatureSpec(
            base_features=("rsi", "macd", "atr"),
            timeframes=("1m", "5m"),
            lookback_periods=(5, 10),
        )
        expander = FeatureExpander(spec)
        # 100 bars of OHLCV data
        ohlcv = {
            "1m": np.random.rand(100, 5),  # open, high, low, close, volume
            "5m": np.random.rand(20, 5),
        }
        features = expander.expand(ohlcv)
        # Should have (N, total_features) shape
        assert features.shape[1] == spec.total_features

    def test_expand_with_single_timeframe(self) -> None:
        spec = FeatureSpec(
            base_features=("rsi",),
            timeframes=("1m",),
            lookback_periods=(14,),
        )
        expander = FeatureExpander(spec)
        ohlcv = {"1m": np.random.rand(100, 5)}
        features = expander.expand(ohlcv)
        assert features.shape[1] == 1
        assert not np.any(np.isnan(features[-1]))  # Last row should be valid

    def test_missing_timeframe_returns_nan(self) -> None:
        spec = FeatureSpec(
            base_features=("rsi",),
            timeframes=("1m", "daily"),
            lookback_periods=(14,),
        )
        expander = FeatureExpander(spec)
        ohlcv = {"1m": np.random.rand(100, 5)}  # no "daily"
        features = expander.expand(ohlcv)
        # daily column should be NaN-filled
        assert np.all(np.isnan(features[:, 1]))

    def test_short_data_returns_nan(self) -> None:
        """If data is shorter than lookback period, features are NaN."""
        spec = FeatureSpec(
            base_features=("rsi",),
            timeframes=("1m",),
            lookback_periods=(50,),
        )
        expander = FeatureExpander(spec)
        ohlcv = {"1m": np.random.rand(10, 5)}  # only 10 bars
        features = expander.expand(ohlcv)
        assert np.all(np.isnan(features))

"""Tests for EnhancedFeatureEngineer — 42-feature pandas-ta pipeline."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.ml.enhanced_features import EnhancedFeatureEngineer


def _make_ohlcv(n: int, seed: int = 42) -> pd.DataFrame:
    """Generate synthetic OHLCV data with a DatetimeIndex."""
    rng = np.random.RandomState(seed)
    # Random walk for close prices around 100
    close = 100.0 + np.cumsum(rng.randn(n) * 0.5)
    high = close + rng.uniform(0.2, 1.5, n)
    low = close - rng.uniform(0.2, 1.5, n)
    opn = close + rng.randn(n) * 0.3
    volume = rng.uniform(10_000, 500_000, n)

    idx = pd.date_range(
        start="2026-01-05 09:15",
        periods=n,
        freq="1min",
        tz="Asia/Kolkata",
    )
    return pd.DataFrame(
        {"open": opn, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )


class TestEnhancedFeatureEngineer:
    """Tests for the 42-feature pipeline."""

    def test_42_features_computed(self) -> None:
        """200-bar OHLCV produces >= 38 non-NaN feature columns."""
        df = _make_ohlcv(200)
        eng = EnhancedFeatureEngineer()
        result = eng.compute(df)

        assert len(result) == 200
        assert result.shape[1] == 42

        # After dropping NaN rows, at least 38 columns should have data
        # (some indicators need 50+ bars lookback, so early rows are NaN)
        last_row = result.iloc[-1]
        non_nan_count = last_row.notna().sum()
        assert non_nan_count >= 38, (
            f"Expected >= 38 non-NaN features in last row, got {non_nan_count}. "
            f"NaN columns: {list(last_row[last_row.isna()].index)}"
        )

    def test_nan_handling(self) -> None:
        """10-bar input doesn't crash (most features will be NaN)."""
        df = _make_ohlcv(10)
        eng = EnhancedFeatureEngineer()
        result = eng.compute(df)

        assert len(result) == 10
        assert result.shape[1] == 42
        # Shouldn't raise — NaN is acceptable for short input

    def test_empty_input(self) -> None:
        """Empty DataFrame returns empty result with correct columns."""
        df = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        eng = EnhancedFeatureEngineer()
        result = eng.compute(df)

        assert result.empty
        assert list(result.columns) == eng.feature_names

    def test_feature_names_stable(self) -> None:
        """feature_names property matches column count; key features present."""
        eng = EnhancedFeatureEngineer()
        names = eng.feature_names

        assert len(names) == 42

        # Key features from each group must be present
        for key in ["rsi_14", "atr_14_pct", "bb_position", "minute_of_day"]:
            assert key in names, f"Missing key feature: {key}"

        # Compute and verify column names match
        df = _make_ohlcv(50)
        result = eng.compute(df)
        assert list(result.columns) == names

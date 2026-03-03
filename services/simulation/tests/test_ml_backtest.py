"""Tests for ML Backtest Integration."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import numpy as np
import pytest

from src.parity.ml_backtest import (
    MLBacktestConfig,
    MLBacktestResult,
    _compute_ml_features,
    run_ml_backtest,
)


def _make_candles(n: int = 300, symbol: str = "NSE:RELIANCE-EQ") -> list[dict]:
    """Generate synthetic OHLCV candles with realistic price action."""
    rng = np.random.default_rng(42)
    base = 2000.0
    candles: list[dict] = []
    ts = 1_700_000_000_000  # epoch ms
    for i in range(n):
        drift = 0.001 * np.sin(i / 30)  # slight trend cycling
        ret = drift + rng.normal(0, 0.01)
        base *= 1 + ret
        o = base
        h = base * (1 + abs(rng.normal(0, 0.005)))
        low = base * (1 - abs(rng.normal(0, 0.005)))
        c = base * (1 + rng.normal(0, 0.003))
        vol = int(rng.integers(50_000, 500_000))
        candles.append({
            "timestamp": ts + i * 60_000,
            "symbol": symbol,
            "open": round(o, 2),
            "high": round(h, 2),
            "low": round(low, 2),
            "close": round(c, 2),
            "volume": vol,
        })
    return candles


class TestMLBacktest:
    """Test ML backtest pipeline."""

    @pytest.mark.asyncio
    async def test_basic_ml_backtest_run(self) -> None:
        """ML backtest returns valid MLBacktestResult with model accuracy."""
        candles = _make_candles(300)

        with patch(
            "src.parity.ml_backtest._load_candles",
            new_callable=AsyncMock,
            return_value=candles,
        ):
            config = MLBacktestConfig(
                strategy_name="ml_signal",
                symbols=["NSE:RELIANCE-EQ"],
                start_date="2025-01-01",
                end_date="2025-06-30",
                initial_capital=1_000_000.0,
                model_type="logistic",
                train_pct=0.7,
            )
            result = await run_ml_backtest(config, dsn="")

        assert isinstance(result, MLBacktestResult)
        # Model accuracy should be a valid probability
        assert 0.0 <= result.model_accuracy <= 1.0
        # Should have feature importance dict
        assert isinstance(result.feature_importance, dict)
        assert len(result.feature_importance) > 0
        # Backtest metrics should be populated
        assert result.total_trades >= 0
        assert isinstance(result.equity_curve, list)
        assert result.elapsed_ms >= 0

    @pytest.mark.asyncio
    async def test_feature_importance_output_shape(self) -> None:
        """Feature importance dict has correct keys and numeric values."""
        candles = _make_candles(300)

        with patch(
            "src.parity.ml_backtest._load_candles",
            new_callable=AsyncMock,
            return_value=candles,
        ):
            config = MLBacktestConfig(
                strategy_name="ml_signal",
                symbols=["NSE:RELIANCE-EQ"],
                start_date="2025-01-01",
                end_date="2025-06-30",
                initial_capital=1_000_000.0,
                model_type="logistic",
                train_pct=0.8,
            )
            result = await run_ml_backtest(config, dsn="")

        fi = result.feature_importance
        # Each feature should map to a numeric importance value
        for name, val in fi.items():
            assert isinstance(name, str), f"Feature name must be str, got {type(name)}"
            assert isinstance(val, float), f"Importance must be float, got {type(val)}"


class TestComputeMLFeatures:
    """Test the inline feature computation helper."""

    def test_feature_matrix_shape(self) -> None:
        """Feature matrix has correct rows and columns."""
        candles = _make_candles(200)
        features, labels = _compute_ml_features(candles)

        # Should lose some rows to warmup (RSI needs 14+, EMA needs period bars)
        assert features.shape[0] == labels.shape[0]
        assert features.shape[0] > 0
        # At least 5 features expected
        assert features.shape[1] >= 5

    def test_labels_are_binary(self) -> None:
        """Labels should be 0 or 1 (next-bar return direction)."""
        candles = _make_candles(200)
        _, labels = _compute_ml_features(candles)

        unique = set(labels.tolist())
        assert unique.issubset({0, 1}), f"Labels must be binary, got {unique}"

    def test_no_nan_in_features(self) -> None:
        """Feature matrix should have no NaN values after warmup trimming."""
        candles = _make_candles(200)
        features, _ = _compute_ml_features(candles)

        assert not np.any(np.isnan(features)), "Features contain NaN"

    def test_empty_candles(self) -> None:
        """Empty candle list returns empty arrays."""
        features, labels = _compute_ml_features([])
        assert features.shape[0] == 0
        assert labels.shape[0] == 0

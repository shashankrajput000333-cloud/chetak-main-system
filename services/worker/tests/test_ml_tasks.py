"""Tests for ML training tasks and label generation (pure logic, mocked infra)."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.model_trainer import _generate_labels


class TestLabelGeneration:
    """Verify buy/sell/hold label generation from close prices."""

    def test_upward_trend_generates_buy_labels(self):
        # Steadily rising prices => forward returns > +0.2%
        closes = np.array([100.0 + i * 0.5 for i in range(20)], dtype=np.float64)
        labels = _generate_labels(closes, forward_bars=5)
        # Most labels should be buy (1) since price is rising
        assert labels[0] == 1  # buy

    def test_downward_trend_generates_sell_labels(self):
        # Steadily falling prices => forward returns < -0.2%
        closes = np.array([200.0 - i * 0.5 for i in range(20)], dtype=np.float64)
        labels = _generate_labels(closes, forward_bars=5)
        assert labels[0] == 2  # sell

    def test_flat_market_generates_hold_labels(self):
        # Flat prices => forward returns ~0%
        closes = np.array([100.0] * 20, dtype=np.float64)
        labels = _generate_labels(closes, forward_bars=5)
        assert all(label == 0 for label in labels)  # all hold

    def test_last_bars_are_always_hold(self):
        # Last forward_bars entries can't see forward => hold (0)
        closes = np.array([100.0 + i * 2.0 for i in range(20)], dtype=np.float64)
        forward_bars = 5
        labels = _generate_labels(closes, forward_bars=forward_bars)
        # Last 5 should all be hold
        assert all(labels[i] == 0 for i in range(len(closes) - forward_bars, len(closes)))


class TestModelTrainerMetadata:
    """Verify model trainer returns correct metadata structure."""

    @pytest.mark.asyncio
    async def test_insufficient_data_returns_skipped(self):
        from src.ml.model_trainer import ModelTrainer

        trainer = ModelTrainer(database_url="postgresql://fake:5432/db")
        # Monkey-patch _fetch_candles to return too few candles
        trainer._fetch_candles = lambda *a, **kw: _async_return([{"close": 100}] * 10)  # type: ignore[assignment]
        result = await trainer.train(symbol="TEST", lookback_days=7)
        assert result["status"] == "skipped"
        assert result["reason"] == "insufficient_data"


async def _async_return(value):
    """Helper to create an awaitable returning a value."""
    return value

"""Tests for MetaLabeler signal gate."""

from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pytest

from src.ml.meta_labeler import MetaLabeler, MetaLabelResult


@pytest.fixture
def labeler() -> MetaLabeler:
    return MetaLabeler(confidence_threshold=0.5, min_trades=200)


@pytest.fixture
def dummy_signal() -> MagicMock:
    sig = MagicMock()
    sig.symbol = "NSE:RELIANCE"
    sig.side = "BUY"
    sig.confidence = 0.8
    return sig


class TestMetaLabeler:
    """MetaLabeler signal gate tests."""

    def test_gates_low_confidence(
        self, labeler: MetaLabeler, dummy_signal: MagicMock,
    ) -> None:
        """Model returns P(1)=0.3 → should_trade=False."""
        labeler._model = MagicMock()
        labeler._model.predict_proba = MagicMock(
            return_value=np.array([[0.7, 0.3]]),
        )
        labeler._min_trades = 0  # bypass warm-up guard

        result = labeler.evaluate(
            signal=dummy_signal,
            features=np.array([1.0, 2.0, 3.0]),
            regime="trending",
            strategy_win_rate=0.55,
            volatility=0.02,
        )

        assert not result.should_trade
        assert result.confidence == pytest.approx(0.3)

    def test_passes_high_confidence(
        self, labeler: MetaLabeler, dummy_signal: MagicMock,
    ) -> None:
        """Model returns P(1)=0.85 → should_trade=True."""
        labeler._model = MagicMock()
        labeler._model.predict_proba = MagicMock(
            return_value=np.array([[0.15, 0.85]]),
        )
        labeler._min_trades = 0

        result = labeler.evaluate(
            signal=dummy_signal,
            features=np.array([1.0, 2.0, 3.0]),
            regime="low_vol",
            strategy_win_rate=0.60,
            volatility=0.01,
        )

        assert result.should_trade
        assert result.confidence == pytest.approx(0.85)

    def test_disabled_when_no_model(
        self, labeler: MetaLabeler, dummy_signal: MagicMock,
    ) -> None:
        """No model loaded → passthrough with confidence=1.0."""
        result = labeler.evaluate(
            signal=dummy_signal,
            features=np.array([1.0, 2.0]),
            regime="low_vol",
            strategy_win_rate=0.5,
            volatility=0.0,
        )

        assert result.should_trade
        assert result.confidence == 1.0
        assert "passthrough" in result.reasoning.lower()

    def test_minimum_trades_guard(
        self, labeler: MetaLabeler, dummy_signal: MagicMock,
    ) -> None:
        """Below min_trades → passthrough even with model that would reject."""
        labeler._model = MagicMock()
        labeler._model.predict_proba = MagicMock(
            return_value=np.array([[0.9, 0.1]]),  # Would gate if active
        )
        labeler._trade_count = 50  # Well below 200

        result = labeler.evaluate(
            signal=dummy_signal,
            features=np.array([1.0]),
            regime="crisis",
            strategy_win_rate=0.3,
            volatility=0.05,
        )

        assert result.should_trade
        assert result.confidence == 1.0
        assert "50/200" in result.reasoning

    def test_adjusts_confidence(
        self, labeler: MetaLabeler, dummy_signal: MagicMock,
    ) -> None:
        """Model returns P(1)=0.75 → confidence between 0.5 and 1.0."""
        labeler._model = MagicMock()
        labeler._model.predict_proba = MagicMock(
            return_value=np.array([[0.25, 0.75]]),
        )
        labeler._min_trades = 0

        result = labeler.evaluate(
            signal=dummy_signal,
            features=np.array([1.0, 2.0, 3.0, 4.0]),
            regime="high_vol",
            strategy_win_rate=0.45,
            volatility=0.03,
        )

        assert result.should_trade
        assert 0.5 < result.confidence < 1.0
        assert result.confidence == pytest.approx(0.75)

    def test_reasoning_populated(
        self, labeler: MetaLabeler, dummy_signal: MagicMock,
    ) -> None:
        """Every result has a non-empty reasoning string."""
        # No model
        r1 = labeler.evaluate(
            dummy_signal, np.array([]), "low_vol", 0.5, 0.0,
        )
        assert r1.reasoning

        # With model, below min trades
        labeler._model = MagicMock()
        labeler._trade_count = 10
        r2 = labeler.evaluate(
            dummy_signal, np.array([]), "low_vol", 0.5, 0.0,
        )
        assert r2.reasoning

        # With model, above min trades
        labeler._min_trades = 0
        labeler._model.predict_proba = MagicMock(
            return_value=np.array([[0.4, 0.6]]),
        )
        r3 = labeler.evaluate(
            dummy_signal, np.array([1.0]), "trending", 0.5, 0.01,
        )
        assert r3.reasoning

"""Test that ML predictions are evaluated for accuracy on subsequent ticks."""
from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pytest

from chetak_models.tick import NormalizedTick

from src.strategies.ml_signal import MLSignalStrategy


def _make_tick(symbol: str = "NSE:RELIANCE", price: float = 100.0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        price=price,
        volume=1000,
        timestamp=1000,
        bid=price - 0.05,
        ask=price + 0.05,
    )


class TestMLOutcomeTracking:
    def setup_method(self):
        self.mock_ms = MagicMock()
        self.mock_ms.has_models = True
        self.mock_ms.predict = MagicMock(return_value={"xgboost": 0.7})
        self.mock_ms.record_outcome = MagicMock()

        self.strategy = MLSignalStrategy(model_server=self.mock_ms)
        self.strategy._indicator_state = {"rsi_14": 55.0, "atr_14": 2.0}
        self.strategy._feature_computer = MagicMock()
        self.strategy._feature_computer.compute = MagicMock(
            return_value=np.array([1.0, 2.0, 3.0]),
        )

    def test_no_outcome_on_first_tick(self) -> None:
        """First tick for a symbol should NOT call record_outcome."""
        self.strategy.on_tick(_make_tick(price=100.0))
        self.mock_ms.record_outcome.assert_not_called()

    def test_outcome_recorded_on_second_tick(self) -> None:
        """Second tick should evaluate the first prediction."""
        self.strategy.on_tick(_make_tick(price=100.0))
        self.strategy.on_tick(_make_tick(price=105.0))

        self.mock_ms.record_outcome.assert_called_once()
        call_args = self.mock_ms.record_outcome.call_args
        assert call_args[0][0] == "xgboost"           # model_type
        assert call_args[0][1] == pytest.approx(0.7)   # predicted (positive = buy)
        assert call_args[0][2] > 0                      # actual (price went UP)

    def test_correct_negative_prediction(self) -> None:
        """Negative prediction + price drop = correct."""
        self.mock_ms.predict = MagicMock(return_value={"xgboost": -0.6})
        self.strategy.on_tick(_make_tick(price=100.0))
        self.strategy.on_tick(_make_tick(price=95.0))

        call_args = self.mock_ms.record_outcome.call_args
        assert call_args[0][1] == pytest.approx(-0.6)  # predicted (sell)
        assert call_args[0][2] < 0                       # actual (price went DOWN)

    def test_different_symbols_independent(self) -> None:
        """Predictions for different symbols tracked independently."""
        self.strategy.on_tick(_make_tick(symbol="NSE:RELIANCE", price=100.0))
        self.strategy.on_tick(_make_tick(symbol="NSE:TCS", price=200.0))

        # Neither should trigger record_outcome (first tick for each symbol)
        self.mock_ms.record_outcome.assert_not_called()

        # Second tick for RELIANCE should trigger for RELIANCE only
        self.strategy.on_tick(_make_tick(symbol="NSE:RELIANCE", price=110.0))
        self.mock_ms.record_outcome.assert_called_once()

    def test_no_models_skips_tracking(self) -> None:
        """When no models are loaded, no tracking should happen."""
        self.mock_ms.has_models = False
        self.strategy.on_tick(_make_tick(price=100.0))
        self.strategy.on_tick(_make_tick(price=110.0))
        self.mock_ms.record_outcome.assert_not_called()

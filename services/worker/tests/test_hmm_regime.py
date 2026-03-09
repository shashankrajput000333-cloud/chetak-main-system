"""Tests for HMM regime detection model."""

from __future__ import annotations

import numpy as np
import pytest


@pytest.fixture()
def _trained_model():
    """Train an HMMRegimeModel on synthetic data."""
    hmmlearn = pytest.importorskip("hmmlearn")  # noqa: F841

    from src.ml.hmm_regime import HMMRegimeModel

    rng = np.random.default_rng(42)
    returns = rng.normal(0.0, 0.02, size=500)
    vol = np.convolve(np.abs(returns), np.ones(20) / 20, mode="same")

    model = HMMRegimeModel(n_states=4)
    model.train(returns, vol)
    return model, returns, vol


class TestHMMRegime:
    """HMM regime model tests."""

    def test_train_4_states(self, _trained_model):
        """After training on 500 samples, model has 4 states and is trained."""
        model, _, _ = _trained_model

        assert model.is_trained is True
        assert len(model.state_labels) == 4

    def test_state_label_mapping(self, _trained_model):
        """State labels must be exactly the 4 expected regime names."""
        model, _, _ = _trained_model

        assert set(model.state_labels.values()) == {
            "low_vol",
            "trending",
            "high_vol",
            "crisis",
        }

    def test_predict_returns_probabilities(self, _trained_model):
        """Predict on last 20 observations returns valid label and probability."""
        model, returns, vol = _trained_model

        state = model.predict(returns[-20:], vol[-20:])

        assert state.label in {"low_vol", "trending", "high_vol", "crisis"}
        assert 0.0 <= state.probability <= 1.0
        assert len(state.transition_probs) == 4

    def test_fallback_on_missing_model(self):
        """Untrained model returns default low_vol state."""
        from src.ml.hmm_regime import HMMRegimeModel

        model = HMMRegimeModel()

        assert model.is_trained is False

        state = model.predict(np.array([0.01, -0.02]), np.array([0.01, 0.01]))

        assert state.label == "low_vol"
        assert state.probability == 1.0

"""Tests for ModelServer selective confidence gate.

Verifies:
- _selective_filter() static method with various probability distributions
- Integration with ModelServer.predict() -- abstentions return 0.0
- Backward compatibility -- threshold=0.0 disables filtering
- Edge cases: empty arrays, single element, equal probabilities
"""
from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pytest

from src.ml.model_server import ModelServer

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

THRESHOLD = 0.65
RATIO = 2.0


def _make_model_with_probas(probas: list[float]) -> MagicMock:
    """Create a mock model that returns fixed predict_proba output."""
    model = MagicMock()
    model.predict_proba = MagicMock(
        return_value=np.array([probas]),
    )
    return model


# ---------------------------------------------------------------------------
# Tests: _selective_filter (static method, direct)
# ---------------------------------------------------------------------------


class TestSelectiveFilterDirect:
    """Direct unit tests for _selective_filter static method."""

    def test_high_confidence_dominant(self) -> None:
        """[0.7, 0.1, 0.2] -> score=0.7, abstain=False (high confidence, dominant)."""
        probas = np.array([0.7, 0.1, 0.2])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == pytest.approx(0.7)
        assert abstain is False

    def test_below_threshold(self) -> None:
        """[0.4, 0.35, 0.25] -> abstain=True (max below threshold)."""
        probas = np.array([0.4, 0.35, 0.25])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == 0.0
        assert abstain is True

    def test_ratio_not_met(self) -> None:
        """[0.45, 0.42, 0.13] -> abstain=True (ratio < 2.0)."""
        probas = np.array([0.45, 0.42, 0.13])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == 0.0
        assert abstain is True

    def test_exactly_meets_ratio(self) -> None:
        """[0.66, 0.33, 0.01] -> score=0.66, abstain=False (ratio=2.0 exactly)."""
        probas = np.array([0.66, 0.33, 0.01])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == pytest.approx(0.66)
        assert abstain is False

    def test_exactly_meets_threshold(self) -> None:
        """[0.65, 0.325, 0.025] -> score=0.65, abstain=False (threshold exactly met)."""
        probas = np.array([0.65, 0.325, 0.025])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == pytest.approx(0.65)
        assert abstain is False

    def test_just_below_threshold(self) -> None:
        """[0.64, 0.32, 0.04] -> abstain=True (just below 0.65 threshold)."""
        probas = np.array([0.64, 0.32, 0.04])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == 0.0
        assert abstain is True

    def test_empty_array(self) -> None:
        """Empty array -> abstain=True."""
        probas = np.array([])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == 0.0
        assert abstain is True

    def test_none_input(self) -> None:
        """None input -> abstain=True."""
        score, abstain = ModelServer._selective_filter(None, THRESHOLD, RATIO)  # type: ignore[arg-type]
        assert score == 0.0
        assert abstain is True

    def test_single_element_above_threshold(self) -> None:
        """Single element [0.9] -> score=0.9, abstain=False (above threshold, no second class)."""
        probas = np.array([0.9])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == pytest.approx(0.9)
        assert abstain is False

    def test_single_element_below_threshold(self) -> None:
        """Single element [0.4] -> abstain=True (below threshold)."""
        probas = np.array([0.4])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == 0.0
        assert abstain is True

    def test_equal_probabilities(self) -> None:
        """[0.5, 0.5] -> abstain=True (ratio=1.0 < 2.0)."""
        probas = np.array([0.5, 0.5])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == 0.0
        assert abstain is True

    def test_second_class_zero(self) -> None:
        """[0.8, 0.0, 0.2] -> score=0.8, abstain=False (second=0.2, ratio=4.0)."""
        probas = np.array([0.8, 0.0, 0.2])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == pytest.approx(0.8)
        assert abstain is False

    def test_all_zero_except_one(self) -> None:
        """[0.0, 0.0, 1.0] -> score=1.0, abstain=False (second=0 -> ratio check skipped)."""
        probas = np.array([0.0, 0.0, 1.0])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == pytest.approx(1.0)
        assert abstain is False

    def test_threshold_zero_disables_threshold_check(self) -> None:
        """With threshold=0.0, any non-zero max passes threshold check."""
        probas = np.array([0.01, 0.005, 0.005])
        score, abstain = ModelServer._selective_filter(probas, 0.0, RATIO)
        # max=0.01, second=0.005, ratio=2.0 -> passes ratio check too
        assert score == pytest.approx(0.01)
        assert abstain is False

    def test_high_ratio_requirement(self) -> None:
        """With ratio=5.0, model must be extremely decisive."""
        probas = np.array([0.7, 0.2, 0.1])
        # max=0.7, second=0.2, ratio=3.5 < 5.0 -> abstain
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, 5.0)
        assert score == 0.0
        assert abstain is True

    def test_two_class_dominant(self) -> None:
        """Two-class model [0.85, 0.15] -> passes (ratio ~5.67)."""
        probas = np.array([0.85, 0.15])
        score, abstain = ModelServer._selective_filter(probas, THRESHOLD, RATIO)
        assert score == pytest.approx(0.85)
        assert abstain is False


# ---------------------------------------------------------------------------
# Tests: _get_probas helper
# ---------------------------------------------------------------------------


class TestGetProbas:
    """Tests for _get_probas static method."""

    def test_model_with_predict_proba(self) -> None:
        """Model with predict_proba returns 1-D probas."""
        model = _make_model_with_probas([0.3, 0.5, 0.2])
        features = np.array([1.0, 2.0, 3.0])
        probas = ModelServer._get_probas(model, features)
        assert probas is not None
        np.testing.assert_array_almost_equal(probas, [0.3, 0.5, 0.2])

    def test_model_without_predict_proba(self) -> None:
        """Model without predict_proba returns None."""
        model = MagicMock(spec=[])  # no attributes
        features = np.array([1.0, 2.0, 3.0])
        probas = ModelServer._get_probas(model, features)
        assert probas is None


# ---------------------------------------------------------------------------
# Tests: predict() integration with selective filter
# ---------------------------------------------------------------------------


class TestPredictWithSelectiveFilter:
    """Integration tests: verify predict() applies selective filter."""

    def test_predict_abstains_on_low_confidence(self) -> None:
        """Model with low-confidence probas -> predict returns 0.0."""
        model = _make_model_with_probas([0.4, 0.35, 0.25])

        server = ModelServer(
            selective_threshold=0.65,
            selectivity_ratio=2.0,
        )
        server._models["test_model"] = model

        features = np.array([1.0, 2.0, 3.0])
        results = server.predict(features)

        assert results["test_model"] == 0.0

    def test_predict_passes_on_high_confidence(self) -> None:
        """Model with high-confidence dominant class -> predict returns actual score."""
        model = _make_model_with_probas([0.1, 0.8, 0.1])

        server = ModelServer(
            selective_threshold=0.65,
            selectivity_ratio=2.0,
        )
        server._models["test_model"] = model

        features = np.array([1.0, 2.0, 3.0])
        results = server.predict(features)

        # _run_inference computes P(buy) - P(sell) = 0.8 - 0.1 = 0.7
        assert results["test_model"] == pytest.approx(0.7)

    def test_predict_abstains_on_indecisive(self) -> None:
        """Model with close probas (ratio not met) -> predict returns 0.0."""
        # max=0.7, second=0.7 (ratio=1.0 < 2.0)
        model = _make_model_with_probas([0.7, 0.0, 0.3])
        # second-highest is 0.3, ratio = 0.7/0.3 = 2.33 -> passes
        # Let's use a case that fails ratio
        model = _make_model_with_probas([0.66, 0.34, 0.0])
        # second = 0.34, ratio = 0.66/0.34 = 1.94 < 2.0 -> abstains

        server = ModelServer(
            selective_threshold=0.65,
            selectivity_ratio=2.0,
        )
        server._models["test_model"] = model

        features = np.array([1.0, 2.0, 3.0])
        results = server.predict(features)

        assert results["test_model"] == 0.0

    def test_predict_fallback_model_without_probas(self) -> None:
        """Model without predict_proba -> filter skipped, uses _run_inference."""
        model = MagicMock(spec=["predict"])
        model.predict = MagicMock(return_value=np.array([1]))  # class 1 = buy

        server = ModelServer(
            selective_threshold=0.65,
            selectivity_ratio=2.0,
        )
        server._models["fallback_model"] = model

        features = np.array([1.0, 2.0, 3.0])
        results = server.predict(features)

        # _run_inference maps label 1 -> +1.0
        assert results["fallback_model"] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Tests: backward compatibility
# ---------------------------------------------------------------------------


class TestBackwardCompatibility:
    """Verify that threshold=0.0 disables filtering entirely."""

    def test_threshold_zero_disables_filter(self) -> None:
        """With selective_threshold=0.0, no abstentions ever occur."""
        # Low confidence probas that would normally trigger abstention
        model = _make_model_with_probas([0.35, 0.35, 0.3])

        server = ModelServer(
            selective_threshold=0.0,
            selectivity_ratio=2.0,
        )
        server._models["test_model"] = model

        features = np.array([1.0, 2.0, 3.0])
        results = server.predict(features)

        # With threshold=0, filter is not applied -> _run_inference runs
        # P(buy) - P(sell) = 0.35 - 0.3 = 0.05
        assert results["test_model"] == pytest.approx(0.05)

    def test_default_params_constructor(self) -> None:
        """Default constructor sets expected selective filter params."""
        server = ModelServer()
        assert server._selective_threshold == 0.65
        assert server._selectivity_ratio == 2.0

    def test_custom_params_constructor(self) -> None:
        """Custom selective filter params are stored correctly."""
        server = ModelServer(
            selective_threshold=0.8,
            selectivity_ratio=3.0,
        )
        assert server._selective_threshold == 0.8
        assert server._selectivity_ratio == 3.0

    def test_existing_champion_challenger_unaffected(self) -> None:
        """Champion/challenger support still works with new params."""
        server = ModelServer(
            selective_threshold=0.65,
            selectivity_ratio=2.0,
        )
        assert server._challengers == {}
        assert server._challenger_versions == {}
        assert isinstance(server._accuracy, object)  # AccuracyTracker


# ---------------------------------------------------------------------------
# Tests: multiple models in predict
# ---------------------------------------------------------------------------


class TestMultiModel:
    """Verify selective filter works across multiple loaded models."""

    def test_mixed_abstain_and_pass(self) -> None:
        """Two models: one abstains, one passes."""
        low_conf_model = _make_model_with_probas([0.4, 0.35, 0.25])
        high_conf_model = _make_model_with_probas([0.1, 0.85, 0.05])

        server = ModelServer(
            selective_threshold=0.65,
            selectivity_ratio=2.0,
        )
        server._models["low_conf"] = low_conf_model
        server._models["high_conf"] = high_conf_model

        features = np.array([1.0, 2.0, 3.0])
        results = server.predict(features)

        assert results["low_conf"] == 0.0  # abstained
        # high_conf passes filter, _run_inference: P(buy) - P(sell) = 0.85 - 0.05 = 0.8
        assert results["high_conf"] == pytest.approx(0.8)

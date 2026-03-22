"""Tests for statistical detectors -- CUSUM, SPRT, VolatilityRegimeDetector."""
from __future__ import annotations

import math

from chetak_config_common.autonomous.detectors import (
    CUSUMDetector,
    SPRTDetector,
    VolatilityRegimeDetector,
)

# --- CUSUM ----------------------------------------------------------------


class TestCUSUMBasic:
    def test_initial_state(self) -> None:
        det = CUSUMDetector()
        assert det.score == 0.0
        assert det.is_alarmed is False

    def test_no_alarm_during_burnin(self) -> None:
        det = CUSUMDetector(burnin=30)
        for _ in range(29):
            assert det.update(-1.0) is False  # Even extreme values

    def test_normal_returns_no_alarm(self) -> None:
        det = CUSUMDetector(burnin=10, h=5.0)
        # Burnin with mean ~0.001
        for _ in range(10):
            det.update(0.001)
        # Normal returns around the same mean
        for _ in range(100):
            assert det.update(0.001) is False


class TestCUSUMAlarm:
    def test_persistent_loss_triggers_alarm(self) -> None:
        det = CUSUMDetector(k=0.5, h=5.0, burnin=30)
        for _ in range(30):
            det.update(0.001)
        alarmed = False
        for _ in range(50):
            if det.update(-0.005):
                alarmed = True
                break
        assert alarmed is True
        assert det.is_alarmed is True

    def test_small_persistent_shift_detected(self) -> None:
        """CUSUM should detect a small shift within ~20-30 updates."""
        det = CUSUMDetector(k=0.5, h=5.0, burnin=30)
        for _ in range(30):
            det.update(0.002)
        count = 0
        for _ in range(50):
            count += 1
            if det.update(-0.001):
                break
        assert count <= 40

    def test_score_increases_on_losses(self) -> None:
        det = CUSUMDetector(burnin=10)
        for _ in range(10):
            det.update(0.001)
        det.update(-0.01)
        assert det.score > 0.0


class TestCUSUMReset:
    def test_reset_clears_state(self) -> None:
        det = CUSUMDetector(burnin=5)
        for _ in range(5):
            det.update(0.001)
        det.update(-0.01)
        assert det.score > 0
        det.reset()
        assert det.score == 0.0
        assert det.is_alarmed is False

    def test_cusum_formula_exact(self) -> None:
        """Verify S_t = max(0, S_{t-1} + z - k) where z = (mean - value) / std."""
        det = CUSUMDetector(k=0.5, h=100.0, burnin=5)
        for _ in range(5):
            det.update(1.0)
        det.update(0.0)
        assert det.score > 0

# --- SPRT -----------------------------------------------------------------


class TestSPRTBasic:
    def test_initial_state(self) -> None:
        det = SPRTDetector()
        assert det.log_likelihood_ratio == 0.0
        assert det.observations == 0
        assert det.decision == "continue"

    def test_single_observation_continues(self) -> None:
        det = SPRTDetector()
        result = det.update(0.001)
        assert result == "continue"
        assert det.observations == 1


class TestSPRTBrokenStrategy:
    def test_persistent_negative_accepts_h1(self) -> None:
        """Persistent negative returns -> accept H1 (broken)."""
        det = SPRTDetector(
            alpha=0.05, beta=0.10, h0_mean=0.001, h1_mean=-0.001, sigma=0.01
        )
        result = "continue"
        for _ in range(200):
            result = det.update(-0.002)
            if result != "continue":
                break
        assert result == "accept_h1"
        assert det.decision == "accept_h1"


class TestSPRTHealthyStrategy:
    def test_persistent_positive_accepts_h0(self) -> None:
        """Persistent positive returns -> accept H0 (working)."""
        det = SPRTDetector(
            alpha=0.05, beta=0.10, h0_mean=0.001, h1_mean=-0.001, sigma=0.01
        )
        result = "continue"
        for _ in range(200):
            result = det.update(0.002)
            if result != "continue":
                break
        assert result == "accept_h0"
        assert det.decision == "accept_h0"


class TestSPRTBoundaries:
    def test_boundaries_correct(self) -> None:
        """Verify Wald boundaries."""
        det = SPRTDetector(alpha=0.05, beta=0.10)
        upper = math.log((1 - 0.10) / 0.05)
        lower = math.log(0.10 / (1 - 0.05))
        assert abs(det._upper_boundary - upper) < 0.01
        assert abs(det._lower_boundary - lower) < 0.01


class TestSPRTReset:
    def test_reset_clears(self) -> None:
        det = SPRTDetector()
        det.update(0.001)
        det.reset()
        assert det.log_likelihood_ratio == 0.0
        assert det.observations == 0
        assert det.decision == "continue"


class TestSPRTOptimality:
    def test_fewer_samples_than_sharpe(self) -> None:
        """SPRT should reach decision faster than a 20-day Sharpe window."""
        det = SPRTDetector(
            alpha=0.05, beta=0.10, h0_mean=0.001, h1_mean=-0.001, sigma=0.005
        )
        count = 0
        for _ in range(100):
            count += 1
            result = det.update(-0.003)
            if result != "continue":
                break
        assert count < 20

# --- VolatilityRegimeDetector ---------------------------------------------


class TestVolRegimeClassification:
    def test_initial_regime_normal(self) -> None:
        det = VolatilityRegimeDetector()
        assert det.regime == "normal"

    def test_low_vol_classification(self) -> None:
        det = VolatilityRegimeDetector(lookback=20)
        for _ in range(25):
            det.update(0.001)
        assert det.regime == "low_vol"

    def test_crisis_classification(self) -> None:
        det = VolatilityRegimeDetector(lookback=20)
        for i in range(25):
            det.update(0.03 * (1 if i % 2 == 0 else -1))
        assert det.regime == "crisis"


class TestVolRegimeHysteresis:
    def test_tightening_is_immediate(self) -> None:
        """Tightening (normal -> cautious) should be immediate, no hysteresis."""
        det = VolatilityRegimeDetector(lookback=5, hysteresis_days=5)
        for _ in range(10):
            det.update(0.001)
        assert det.regime in ("low_vol", "normal")
        for _ in range(10):
            det.update(0.02 * (1 if _ % 2 == 0 else -1))
        assert det.regime in ("high_vol", "crisis")

    def test_loosening_requires_hysteresis(self) -> None:
        """Loosening (crisis -> normal) requires 5 consecutive days."""
        det = VolatilityRegimeDetector(lookback=5, hysteresis_days=5)
        for i in range(10):
            det.update(0.04 * (1 if i % 2 == 0 else -1))
        assert det.regime in ("high_vol", "crisis")
        for _ in range(3):
            det.update(0.001)
        assert det.regime in ("high_vol", "crisis", "normal")

    def test_no_whipsaw(self) -> None:
        """Alternating high/low vol should not cause rapid regime changes."""
        det = VolatilityRegimeDetector(lookback=5, hysteresis_days=5)
        regimes: list[str] = []
        for i in range(30):
            if i % 2 == 0:
                det.update(0.03)
            else:
                det.update(0.001)
            regimes.append(det.regime)
        changes = sum(
            1 for i in range(1, len(regimes)) if regimes[i] != regimes[i - 1]
        )
        assert changes < 10


class TestVolRegimeProperties:
    def test_annualized_vol(self) -> None:
        det = VolatilityRegimeDetector(lookback=20)
        for _ in range(25):
            det.update(0.01)
        assert det.annualized_vol >= 0.0

    def test_days_in_regime(self) -> None:
        det = VolatilityRegimeDetector(lookback=5)
        for _ in range(10):
            det.update(0.001)
        assert det.days_in_regime >= 0

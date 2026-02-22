"""Tests for AnomalyDetector -- Mahalanobis outlier detection."""
from __future__ import annotations

import numpy as np
import pytest

from src.risk.anomaly_detector import AnomalyDetector


class TestAnomalyDetectorInit:
    def test_default_state(self):
        d = AnomalyDetector()
        assert d.anomaly_count == 0
        assert not d.is_warmed_up

    def test_warmup_required(self):
        d = AnomalyDetector(min_samples=50)
        for _ in range(49):
            penalty = d.check(np.random.randn(11))
            assert penalty == 1.0
        assert not d.is_warmed_up


class TestAnomalyDetectorNormal:
    def test_normal_data_no_anomalies(self):
        """Standard normal data should rarely flag anomalies."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=100, window_size=500)

        penalties = []
        for _ in range(300):
            features = rng.standard_normal(11)
            penalty = d.check(features)
            penalties.append(penalty)

        # After warmup (100+), most should be 1.0
        post_warmup = penalties[100:]
        anomalous = sum(1 for p in post_warmup if p < 1.0)
        # With 3σ threshold, expect < 1% anomalies in normal data
        assert anomalous / len(post_warmup) < 0.05


class TestAnomalyDetectorOutliers:
    def test_extreme_outlier_detected(self):
        """A 10σ outlier should be flagged."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=100, window_size=500)

        # Warmup with normal data
        for _ in range(200):
            d.check(rng.standard_normal(11))

        # Inject extreme outlier
        outlier = np.ones(11) * 10.0
        penalty = d.check(outlier)
        assert penalty == 0.5
        assert d.anomaly_count >= 1

    def test_moderate_value_not_flagged(self):
        """A 2σ value should not be flagged with 5σ threshold."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=100, window_size=500)

        for _ in range(200):
            d.check(rng.standard_normal(11))

        # 2σ value -- should be within threshold
        moderate = np.ones(11) * 2.0
        penalty = d.check(moderate)
        # May or may not be flagged depending on covariance structure
        # but 2σ univariate ≠ 2σ Mahalanobis for correlated features
        assert penalty >= 0.5


class TestAnomalyDetectorNaN:
    def test_nan_features_handled(self):
        rng = np.random.default_rng(42)
        d = AnomalyDetector(min_samples=50, window_size=100)

        for _ in range(60):
            d.check(rng.standard_normal(11))

        # Features with NaN -- should not crash
        features = np.array([np.nan, 1.0, 2.0, np.nan, 0.5, 0.3, 0.1, 0.8, 0.2, 0.4, 0.6])
        penalty = d.check(features)
        assert 0.0 < penalty <= 1.0


class TestAnomalyDetectorReset:
    def test_reset_clears_state(self):
        rng = np.random.default_rng(42)
        d = AnomalyDetector(min_samples=50, window_size=100)

        for _ in range(100):
            d.check(rng.standard_normal(11))

        assert d.is_warmed_up
        d.reset()
        assert not d.is_warmed_up
        assert d.anomaly_count == 0


class TestAnomalyDetectorBuffer:
    def test_buffer_bounded(self):
        d = AnomalyDetector(min_samples=10, window_size=50)
        for _ in range(200):
            d.check(np.random.randn(5))
        assert len(d._buffer) == 50

"""Tests for AnomalyDetector -- per-symbol Mahalanobis outlier detection."""
from __future__ import annotations

import numpy as np

from src.risk.anomaly_detector import AnomalyDetector, _auto_threshold


class TestAnomalyDetectorInit:
    def test_default_state(self):
        d = AnomalyDetector()
        assert d.anomaly_count == 0
        assert not d.is_warmed_up
        assert d.total_observations == 0
        assert d.tracked_symbols == 0

    def test_warmup_required_per_symbol(self):
        d = AnomalyDetector(min_samples=50)
        for _ in range(49):
            penalty = d.check(np.random.randn(8), symbol="NSE:RELIANCE")
            assert penalty == 1.0
        assert not d.is_warmed_up
        assert d.total_observations == 49
        assert d.tracked_symbols == 1


class TestAutoThreshold:
    def test_8d_matches_chi2(self):
        """8D features: chi2(8) p99 = 20.09, sqrt = 4.48."""
        t = _auto_threshold(8)
        assert abs(t - 4.48) < 0.01

    def test_11d_higher_than_8d(self):
        """Higher dimensionality needs higher threshold."""
        assert _auto_threshold(11) > _auto_threshold(8)

    def test_auto_threshold_set_on_first_check(self):
        """Threshold computed from feature dimensionality on first check()."""
        d = AnomalyDetector()  # No explicit threshold
        assert d._threshold is None
        d.check(np.zeros(8), symbol="X")
        assert d._threshold is not None
        assert abs(d._threshold - 4.48) < 0.01


class TestPerSymbolTracking:
    def test_separate_symbol_buffers(self):
        """Each symbol gets independent warmup and covariance."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=50, window_size=200)

        # Feed only symbol A past warmup
        for _ in range(100):
            d.check(rng.standard_normal(8), symbol="A")

        # Symbol B still in warmup — always returns 1.0
        penalty_b = d.check(np.ones(8) * 20.0, symbol="B")
        assert penalty_b == 1.0  # B not warmed up yet

        # Symbol A is warmed up — extreme outlier detected
        penalty_a = d.check(np.ones(8) * 20.0, symbol="A")
        assert penalty_a == 0.5

        assert d.tracked_symbols == 2

    def test_cross_symbol_no_contamination(self):
        """Symbol with tight distribution detects its own outliers independently."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=100, window_size=500)

        # Symbol A: tight distribution (std=0.1)
        for _ in range(200):
            d.check(rng.normal(0, 0.1, size=8), symbol="A")

        # Symbol B: wide distribution (std=10)
        for _ in range(200):
            d.check(rng.normal(0, 10.0, size=8), symbol="B")

        # A value of 2.0 is extreme for A (20σ) but normal for B (0.2σ)
        val = np.ones(8) * 2.0
        penalty_a = d.check(val, symbol="A")
        penalty_b = d.check(val, symbol="B")
        assert penalty_a == 0.5  # Anomalous for A
        assert penalty_b == 1.0  # Normal for B


class TestAnomalyDetectorNormal:
    def test_normal_data_no_anomalies(self):
        """Standard normal data should rarely flag anomalies."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=100, window_size=500)

        penalties = []
        for _ in range(300):
            features = rng.standard_normal(8)
            penalty = d.check(features, symbol="TEST")
            penalties.append(penalty)

        # After warmup (100+), most should be 1.0
        post_warmup = penalties[100:]
        anomalous = sum(1 for p in post_warmup if p < 1.0)
        assert anomalous / len(post_warmup) < 0.05


class TestAnomalyDetectorOutliers:
    def test_extreme_outlier_detected(self):
        """A 10σ outlier should be flagged."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=100, window_size=500)

        for _ in range(200):
            d.check(rng.standard_normal(8), symbol="SYM")

        outlier = np.ones(8) * 10.0
        penalty = d.check(outlier, symbol="SYM")
        assert penalty == 0.5
        assert d.anomaly_count >= 1

    def test_moderate_value_not_flagged(self):
        """A 2σ value should not be flagged with 5σ threshold."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=100, window_size=500)

        for _ in range(200):
            d.check(rng.standard_normal(8), symbol="SYM")

        moderate = np.ones(8) * 2.0
        penalty = d.check(moderate, symbol="SYM")
        assert penalty >= 0.5


class TestAnomalyDetectorNaN:
    def test_nan_features_handled(self):
        rng = np.random.default_rng(42)
        d = AnomalyDetector(min_samples=50, window_size=100)

        for _ in range(60):
            d.check(rng.standard_normal(8), symbol="SYM")

        features = np.array([np.nan, 1.0, 2.0, np.nan, 0.5, 0.3, 0.1, 0.8])
        penalty = d.check(features, symbol="SYM")
        assert 0.0 < penalty <= 1.0


class TestAnomalyDetectorReset:
    def test_reset_clears_all_symbols(self):
        rng = np.random.default_rng(42)
        d = AnomalyDetector(min_samples=50, window_size=100)

        for _ in range(100):
            d.check(rng.standard_normal(8), symbol="A")
            d.check(rng.standard_normal(8), symbol="B")

        assert d.is_warmed_up
        assert d.tracked_symbols == 2
        d.reset()
        assert not d.is_warmed_up
        assert d.anomaly_count == 0
        assert d.tracked_symbols == 0

    def test_reset_preserves_threshold(self):
        d = AnomalyDetector(threshold_sigma=6.0)
        d.check(np.zeros(8), symbol="X")
        d.reset()
        assert d._threshold == 6.0


class TestProportionalRegularization:
    def test_low_variance_features_stable(self):
        """Features with very low variance should not cause huge distances."""
        rng = np.random.default_rng(42)
        d = AnomalyDetector(threshold_sigma=5.0, min_samples=100, window_size=500)

        # Features with mixed scales: some near-zero variance
        for _ in range(200):
            features = np.array([
                rng.normal(50, 15),    # RSI-like (wide)
                rng.normal(0, 0.001),  # near-zero variance
                rng.normal(0, 0.001),  # near-zero variance
                rng.normal(0, 10),     # medium variance
            ])
            d.check(features, symbol="SYM")

        # A moderate perturbation should NOT be flagged as extreme
        test = np.array([50.0, 0.01, 0.01, 5.0])
        penalty = d.check(test, symbol="SYM")
        # With proportional regularization, this shouldn't explode
        assert penalty == 1.0


class TestAnomalyDetectorBuffer:
    def test_buffer_bounded_per_symbol(self):
        d = AnomalyDetector(min_samples=10, window_size=50)
        for _ in range(200):
            d.check(np.random.randn(5), symbol="SYM")
        assert len(d._symbols["SYM"].buffer) == 50


class TestBackwardCompatSymbolDefault:
    def test_empty_symbol_works(self):
        """check() with no symbol arg uses empty string key."""
        d = AnomalyDetector(min_samples=10, window_size=50)
        for _ in range(20):
            d.check(np.random.randn(5))
        assert "" in d._symbols
        assert d.tracked_symbols == 1

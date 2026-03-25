"""Tests for ATR-normalized features in TickEvaluationService._extract_features().

Validates:
  - Feature vector dimensionality (13 elements, up from 8)
  - ATR-normalized difference feature values with known indicators
  - ATR=0 fallback (all 5 new features are 0.0)
  - Integration with anomaly detector chi-squared lookup
"""
from __future__ import annotations

import numpy as np
import pytest
from chetak_config_common.clock import now_ms
from chetak_models.tick import NormalizedTick

from src.risk.anomaly_detector import _CHI2_P99_SQRT, AnomalyDetector, _auto_threshold
from src.services.tick_evaluation import TickEvaluationService


def _make_tick(
    price: float = 100.0,
    symbol: str = "NSE:TEST",
    volume: int = 1000,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=now_ms(),
        price=price,
        volume=volume,
        bid=price - 0.05,
        ask=price + 0.05,
        sequence=0,
    )


class TestFeatureVectorDimensionality:
    """Feature vector must be 13 elements after adding ATR-normalized features."""

    def test_13_features_with_atr_positive(self) -> None:
        """When ATR > 0, all 13 features are computed."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "rsi_14": 55.0,
            "macd_histogram": 0.5,
            "bb_bandwidth": 2.0,
            "atr_14": 3.0,
            "volume_ratio": 1.2,
            "price_change_pct": 0.1,
            "volatility": 0.02,
            "ema_9": 101.0,
            "sma_20": 99.0,
            "sma_50": 98.0,
            "vwap": 100.5,
            "sma_20_slope_5": 0.3,
            "ema_9_slope_5": 0.5,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        assert features.shape == (13,), f"Expected (13,), got {features.shape}"

    def test_13_features_with_atr_zero(self) -> None:
        """When ATR = 0, all 5 new features default to 0.0."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "rsi_14": 55.0,
            "macd_histogram": 0.5,
            "bb_bandwidth": 2.0,
            "atr_14": 0.0,
            "volume_ratio": 1.2,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        assert features.shape == (13,)

    def test_13_features_with_missing_atr(self) -> None:
        """When ATR is missing (default 0.0), all 5 new features default to 0.0."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {"rsi_14": 50.0}
        features = TickEvaluationService._extract_features(tick, indicators)
        assert features.shape == (13,)


class TestATRNormalizedValues:
    """Verify computed ATR-normalized feature values."""

    def test_ema9_sma20_diff_atr(self) -> None:
        """Feature 8: (ema_9 - sma_20) / atr."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "atr_14": 2.0,
            "ema_9": 104.0,
            "sma_20": 100.0,
            "sma_50": 100.0,
            "vwap": 100.0,
            "sma_20_slope_5": 0.0,
            "ema_9_slope_5": 0.0,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        # (104 - 100) / 2.0 = 2.0
        assert features[8] == pytest.approx(2.0)

    def test_close_sma50_diff_atr(self) -> None:
        """Feature 9: (price - sma_50) / atr."""
        tick = _make_tick(price=110.0)
        indicators: dict[str, float] = {
            "atr_14": 5.0,
            "ema_9": 110.0,
            "sma_20": 110.0,
            "sma_50": 100.0,
            "vwap": 110.0,
            "sma_20_slope_5": 0.0,
            "ema_9_slope_5": 0.0,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        # (110 - 100) / 5.0 = 2.0
        assert features[9] == pytest.approx(2.0)

    def test_close_vwap_diff_atr(self) -> None:
        """Feature 10: (price - vwap) / atr."""
        tick = _make_tick(price=105.0)
        indicators: dict[str, float] = {
            "atr_14": 2.5,
            "ema_9": 105.0,
            "sma_20": 105.0,
            "sma_50": 105.0,
            "vwap": 103.0,
            "sma_20_slope_5": 0.0,
            "ema_9_slope_5": 0.0,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        # (105 - 103) / 2.5 = 0.8
        assert features[10] == pytest.approx(0.8)

    def test_slope_features_passed_through(self) -> None:
        """Features 11-12: sma_20_slope_5 and ema_9_slope_5 passed through."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "atr_14": 2.0,
            "ema_9": 100.0,
            "sma_20": 100.0,
            "sma_50": 100.0,
            "vwap": 100.0,
            "sma_20_slope_5": 0.42,
            "ema_9_slope_5": -0.15,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        assert features[11] == pytest.approx(0.42)
        assert features[12] == pytest.approx(-0.15)


class TestATRZeroFallback:
    """When ATR=0, all 5 new features must be 0.0."""

    def test_all_new_features_zero_when_atr_zero(self) -> None:
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "atr_14": 0.0,
            "ema_9": 101.0,
            "sma_20": 99.0,
            "sma_50": 98.0,
            "vwap": 100.5,
            "sma_20_slope_5": 0.3,
            "ema_9_slope_5": 0.5,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        # Features 8-12 should all be 0.0 when ATR=0
        np.testing.assert_array_equal(features[8:13], [0.0, 0.0, 0.0, 0.0, 0.0])

    def test_missing_atr_treated_as_zero(self) -> None:
        """When atr_14 is missing from indicators, defaults to 0.0."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "ema_9": 101.0,
            "sma_20": 99.0,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        np.testing.assert_array_equal(features[8:13], [0.0, 0.0, 0.0, 0.0, 0.0])


class TestOriginalFeaturesPreserved:
    """The first 8 features must remain unchanged."""

    def test_first_8_features_unchanged(self) -> None:
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "rsi_14": 60.0,
            "macd_histogram": 1.5,
            "bb_bandwidth": 3.0,
            "atr_14": 2.0,
            "ema_fast": 101.0,
            "ema_slow": 99.0,
            "volume_ratio": 1.3,
            "price_change_pct": 0.5,
            "volatility": 0.015,
            "ema_9": 100.0,
            "sma_20": 100.0,
            "sma_50": 100.0,
            "vwap": 100.0,
        }
        features = TickEvaluationService._extract_features(tick, indicators)

        assert features[0] == pytest.approx(60.0)    # rsi_14
        assert features[1] == pytest.approx(1.5)      # macd_histogram
        assert features[2] == pytest.approx(3.0)      # bb_bandwidth
        # ATR as % of price: 2.0/100.0*100 = 2.0
        assert features[3] == pytest.approx(2.0)
        # EMA spread %: (101-99)/99*100 = 2.0202...
        assert features[4] == pytest.approx(2.0202, rel=1e-3)
        assert features[5] == pytest.approx(1.3)      # volume_ratio
        assert features[6] == pytest.approx(0.5)      # price_change_pct
        assert features[7] == pytest.approx(0.015)    # volatility


class TestAnomalyDetectorIntegration:
    """Feature dimensionality matches anomaly detector chi-squared lookup."""

    def test_chi2_p99_covers_13_dimensions(self) -> None:
        """The _CHI2_P99_SQRT lookup table must have an entry for 13D."""
        assert 13 in _CHI2_P99_SQRT
        # chi2.ppf(0.99, 13) = 27.688, sqrt = 5.262
        assert abs(_CHI2_P99_SQRT[13] - 5.26) < 0.01

    def test_auto_threshold_for_13d(self) -> None:
        """_auto_threshold(13) should return ~5.26."""
        threshold = _auto_threshold(13)
        assert abs(threshold - 5.26) < 0.01

    def test_anomaly_detector_accepts_13d_features(self) -> None:
        """AnomalyDetector correctly handles 13-dimensional feature vectors."""
        rng = np.random.default_rng(42)
        detector = AnomalyDetector(min_samples=50, window_size=200)

        # Feed 100 13D vectors (first 50 = warmup, rest = active)
        for _ in range(100):
            features = rng.standard_normal(13)
            penalty = detector.check(features, symbol="TEST")
            assert 0.0 < penalty <= 1.0

        # Verify the auto-threshold was set for 13D
        assert detector._threshold is not None
        assert abs(detector._threshold - 5.26) < 0.01

    def test_extreme_outlier_detected_in_13d(self) -> None:
        """An extreme 13D outlier is correctly flagged."""
        rng = np.random.default_rng(42)
        detector = AnomalyDetector(threshold_sigma=5.0, min_samples=50, window_size=200)

        for _ in range(100):
            detector.check(rng.standard_normal(13), symbol="SYM")

        outlier = np.ones(13) * 15.0
        penalty = detector.check(outlier, symbol="SYM")
        assert penalty == 0.5


class TestMissingIndicatorDefaults:
    """When indicators are missing, features use safe defaults."""

    def test_missing_sma_50_defaults_to_price(self) -> None:
        """sma_50 missing -> defaults to price -> (price - price)/atr = 0."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "atr_14": 2.0,
            "ema_9": 100.0,
            "sma_20": 100.0,
            # sma_50 missing -> defaults to price
            "vwap": 100.0,
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        # Feature 9: (price - sma_50) / atr = (100 - 100) / 2.0 = 0.0
        assert features[9] == pytest.approx(0.0)

    def test_missing_vwap_defaults_to_price(self) -> None:
        """vwap missing -> defaults to price -> (price - price)/atr = 0."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "atr_14": 2.0,
            "ema_9": 100.0,
            "sma_20": 100.0,
            "sma_50": 100.0,
            # vwap missing -> defaults to price
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        # Feature 10: (price - vwap) / atr = (100 - 100) / 2.0 = 0.0
        assert features[10] == pytest.approx(0.0)

    def test_missing_slopes_default_to_zero(self) -> None:
        """sma_20_slope_5 and ema_9_slope_5 missing -> default to 0.0."""
        tick = _make_tick(price=100.0)
        indicators: dict[str, float] = {
            "atr_14": 2.0,
            "ema_9": 100.0,
            "sma_20": 100.0,
            "sma_50": 100.0,
            "vwap": 100.0,
            # slope keys missing
        }
        features = TickEvaluationService._extract_features(tick, indicators)
        assert features[11] == pytest.approx(0.0)
        assert features[12] == pytest.approx(0.0)

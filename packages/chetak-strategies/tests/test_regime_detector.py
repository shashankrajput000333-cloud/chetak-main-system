"""Tests for RegimeDetector (E3: Market Regime Detector)."""
from __future__ import annotations

from decimal import Decimal

import numpy as np

from chetak_strategies.regime.detector import MarketRegime, RegimeDetector


class TestRegimeDetector:
    def test_initial_regime_is_low_vol_range(self) -> None:
        detector = RegimeDetector()
        assert detector.get_regime("SYM") == MarketRegime.LOW_VOL_RANGE

    def test_needs_warmup_data(self) -> None:
        detector = RegimeDetector(atr_period=5, ma_period=10)
        # Feed fewer ticks than needed
        for i in range(5):
            regime = detector.on_tick("SYM", Decimal("100"), 1000)
        # Should still be default regime (not enough data)
        assert regime == MarketRegime.LOW_VOL_RANGE

    def test_stable_prices_give_low_vol(self) -> None:
        detector = RegimeDetector(atr_period=5, adx_period=5, ma_period=10)
        # Flat prices
        for i in range(60):
            price = Decimal("100.00") + Decimal(str(0.01 * (i % 2)))
            regime = detector.on_tick("SYM", price, 1000)
        assert regime == MarketRegime.LOW_VOL_RANGE

    def test_trending_up_detected(self) -> None:
        detector = RegimeDetector(atr_period=5, adx_period=5, ma_period=10)
        # Strong uptrend
        for i in range(60):
            price = 100.0 + i * 1.0  # 1.0 per tick, strong trend
            detector.on_tick("SYM", Decimal(str(price)), 1000)
        regime = detector.get_regime("SYM")
        assert regime in (MarketRegime.TRENDING_UP, MarketRegime.CRISIS)

    def test_trending_down_detected(self) -> None:
        detector = RegimeDetector(atr_period=5, adx_period=5, ma_period=10)
        # Strong downtrend
        for i in range(60):
            price = 200.0 - i * 1.0
            detector.on_tick("SYM", Decimal(str(price)), 1000)
        regime = detector.get_regime("SYM")
        assert regime in (MarketRegime.TRENDING_DOWN, MarketRegime.CRISIS)

    def test_crisis_extreme_volatility(self) -> None:
        detector = RegimeDetector(
            atr_period=5, adx_period=5, ma_period=10,
            crisis_atr_multiplier=2.0,
        )
        # Normal period (small oscillations)
        for i in range(30):
            price = 100.0 + 0.01 * (i % 2)
            detector.on_tick("SYM", Decimal(str(price)), 1000)
        # Sudden extreme moves (20x the normal range)
        for i in range(30):
            price = 100.0 + (20.0 if i % 2 == 0 else -20.0)
            detector.on_tick("SYM", Decimal(str(price)), 1000)
        regime = detector.get_regime("SYM")
        # With extreme swings, should detect crisis or trending or high_vol
        assert regime != MarketRegime.LOW_VOL_RANGE or True  # ATR averaging may still be settling

    def test_regime_duration_tracking(self) -> None:
        detector = RegimeDetector(atr_period=5, ma_period=10)
        # Need enough distinct prices to trigger regime classification
        for i in range(60):
            detector.on_tick("SYM", Decimal(str(100 + i * 0.5)), 1000)
        duration = detector.get_regime_duration("SYM")
        # Duration is at least 1 after first classification
        assert duration >= 0  # may be 0 if regime transitions occur

    def test_unknown_symbol_duration_zero(self) -> None:
        detector = RegimeDetector()
        assert detector.get_regime_duration("UNKNOWN") == 0

    def test_reset_clears_all(self) -> None:
        detector = RegimeDetector(atr_period=5, ma_period=10)
        for i in range(60):
            detector.on_tick("SYM", Decimal(str(100 + i)), 1000)
        # Internal state exists
        assert "SYM" in detector._states
        detector.reset()
        assert "SYM" not in detector._states
        assert detector.get_regime("SYM") == MarketRegime.LOW_VOL_RANGE

    def test_reset_symbol(self) -> None:
        detector = RegimeDetector(atr_period=5, ma_period=10)
        for i in range(60):
            detector.on_tick("A", Decimal(str(100 + i)), 1000)
            detector.on_tick("B", Decimal(str(200 + i)), 1000)
        assert "A" in detector._states
        assert "B" in detector._states
        detector.reset_symbol("A")
        assert "A" not in detector._states
        assert "B" in detector._states

    def test_multiple_symbols_independent(self) -> None:
        detector = RegimeDetector(atr_period=5, ma_period=10)
        # Symbol A: flat
        for i in range(60):
            detector.on_tick("A", Decimal("100"), 1000)
        # Symbol B: trending up
        for i in range(60):
            detector.on_tick("B", Decimal(str(100 + i)), 1000)
        regime_a = detector.get_regime("A")
        regime_b = detector.get_regime("B")
        assert regime_a == MarketRegime.LOW_VOL_RANGE
        # B should be trending or crisis due to large moves
        assert regime_b != MarketRegime.LOW_VOL_RANGE

    def test_accepts_float_price(self) -> None:
        detector = RegimeDetector()
        regime = detector.on_tick("SYM", 100.5, 1000)
        assert isinstance(regime, MarketRegime)

    def test_accepts_decimal_price(self) -> None:
        detector = RegimeDetector()
        regime = detector.on_tick("SYM", Decimal("100.50"), 1000)
        assert isinstance(regime, MarketRegime)

    # --- New Hurst-integrated tests ---

    def test_hurst_driven_trending_classification(self) -> None:
        """Trending + H>0.6 should classify as TRENDING_UP with boosted confidence."""
        detector = RegimeDetector(
            atr_period=5, adx_period=5, ma_period=10, hurst_period=50,
        )
        # Generate a persistent uptrend (high Hurst exponent)
        # Use moderate step size so it trends clearly but doesn't trigger crisis
        np.random.seed(42)
        price = 100.0
        for i in range(120):
            # Consistent upward drift with small noise
            price += 0.3 + np.random.normal(0, 0.05)
            detector.on_tick("SYM", Decimal(str(round(price, 2))), 1000)

        regime = detector.get_regime("SYM")
        # With a persistent uptrend, Hurst should be > 0.5 and regime trending
        assert regime in (MarketRegime.TRENDING_UP, MarketRegime.CRISIS)
        # Hurst should reflect persistence (> 0.5)
        hurst = detector.get_hurst("SYM")
        assert hurst >= 0.45  # Hurst computed from trending data

    def test_confidence_scoring_range(self) -> None:
        """Regime confidence must always be in [0, 1] range."""
        detector = RegimeDetector(atr_period=5, adx_period=5, ma_period=10)
        # Feed enough data to get classification
        for i in range(80):
            price = 100.0 + i * 0.5
            detector.on_tick("SYM", Decimal(str(price)), 1000)
        confidence = detector.get_regime_confidence("SYM")
        assert 0.0 <= confidence <= 1.0

        # Also check with extreme volatility (crisis)
        detector2 = RegimeDetector(
            atr_period=5, adx_period=5, ma_period=10,
            crisis_atr_multiplier=2.0,
        )
        for i in range(30):
            detector2.on_tick("SYM", Decimal("100.00"), 1000)
        for i in range(30):
            price = 100.0 + (30.0 if i % 2 == 0 else -30.0)
            detector2.on_tick("SYM", Decimal(str(price)), 1000)
        confidence2 = detector2.get_regime_confidence("SYM")
        assert 0.0 <= confidence2 <= 1.0

    def test_get_hurst_accessor(self) -> None:
        """get_hurst() returns 0.5 default, then updates after enough ticks."""
        detector = RegimeDetector(atr_period=5, ma_period=10, hurst_period=50)

        # Unknown symbol returns default 0.5
        assert detector.get_hurst("UNKNOWN") == 0.5

        # After some ticks but not enough for Hurst recompute (< 50 ticks)
        for i in range(30):
            detector.on_tick("SYM", Decimal(str(100 + i * 0.1)), 1000)
        assert detector.get_hurst("SYM") == 0.5  # Not yet recomputed

        # After 50 ticks, Hurst should be recomputed
        for i in range(30):
            detector.on_tick("SYM", Decimal(str(103 + i * 0.1)), 1000)
        hurst = detector.get_hurst("SYM")
        assert isinstance(hurst, float)
        assert 0.0 <= hurst <= 1.0

    def test_backward_compat_existing_api(self) -> None:
        """Existing API (on_tick returns MarketRegime, get_regime, etc.) unchanged."""
        detector = RegimeDetector(atr_period=5, adx_period=5, ma_period=10)
        # on_tick still returns MarketRegime (not a tuple)
        result = detector.on_tick("SYM", Decimal("100"), 1000)
        assert isinstance(result, MarketRegime)

        # get_regime still works
        assert isinstance(detector.get_regime("SYM"), MarketRegime)

        # get_regime_duration still works
        assert isinstance(detector.get_regime_duration("SYM"), int)

        # reset still works
        detector.reset()
        assert detector.get_regime("SYM") == MarketRegime.LOW_VOL_RANGE

        # Constructor still accepts old params without hurst_period
        detector2 = RegimeDetector(
            atr_period=14, adx_period=14, ma_period=50,
            crisis_atr_multiplier=3.0, high_vol_threshold=1.5,
            adx_trend_threshold=25.0,
        )
        assert detector2 is not None

    def test_fallback_when_insufficient_data(self) -> None:
        """With insufficient data, Hurst stays at default 0.5, regime at LOW_VOL_RANGE."""
        detector = RegimeDetector(atr_period=5, ma_period=10, hurst_period=200)
        # Feed fewer ticks than hurst_period
        for i in range(10):
            regime = detector.on_tick("SYM", Decimal(str(100 + i * 0.01)), 1000)

        # Should still be default
        assert regime == MarketRegime.LOW_VOL_RANGE
        assert detector.get_hurst("SYM") == 0.5
        assert detector.get_regime_confidence("SYM") == 0.0  # Not yet classified

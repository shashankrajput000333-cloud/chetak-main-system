"""Tests for AdaptiveSizer -- drawdown-aware position sizing."""
from __future__ import annotations

import pytest

from src.positions.adaptive_sizer import AdaptiveSizer


class TestAdaptiveSizerBasic:
    def test_zero_price_returns_zero(self):
        s = AdaptiveSizer()
        assert s.compute(price=0) == 0

    def test_negative_price_returns_zero(self):
        s = AdaptiveSizer()
        assert s.compute(price=-100) == 0

    def test_default_returns_nonzero(self):
        s = AdaptiveSizer(base_capital=1_000_000, target_risk_pct=2.0)
        qty = s.compute(price=1500.0, atr=25.0, win_rate=0.55, avg_win=3000, avg_loss=2000)
        assert qty > 0

    def test_respects_max_position_size(self):
        s = AdaptiveSizer(base_capital=100_000_000)
        qty = s.compute(price=100.0, max_position_size=10)
        assert qty <= 10


class TestKellyScale:
    def test_good_win_rate_scales_higher(self):
        s = AdaptiveSizer()
        # 60% win rate, 2:1 reward:risk -> favorable
        scale_good = s._kelly_scale(0.60, 2.0, 1.0)
        # 45% win rate, 1:1 -> marginal
        scale_bad = s._kelly_scale(0.45, 1.0, 1.0)
        assert scale_good > scale_bad

    def test_capped_at_one(self):
        s = AdaptiveSizer()
        scale = s._kelly_scale(0.80, 5.0, 1.0)
        assert scale <= 1.0

    def test_zero_win_rate_hits_floor(self):
        s = AdaptiveSizer()
        scale = s._kelly_scale(0.0, 1.0, 1.0)
        # Kelly = 0 but cold-start floor = 0.25
        assert scale == 0.25

    def test_balanced_returns_hits_floor(self):
        s = AdaptiveSizer()
        scale = s._kelly_scale(0.50, 1.0, 1.0)
        # 50% win rate, 1:1 -> Kelly = 0, cold-start floor = 0.25
        assert scale == 0.25


class TestVolatilityScale:
    def test_low_atr_full_scale(self):
        s = AdaptiveSizer(target_risk_pct=2.0)
        # ATR = 1% of price, target = 2% -> scale = 2/1 = 1.0 (capped)
        scale = s._volatility_scale(1000, 10)
        assert scale == 1.0

    def test_high_atr_reduces_scale(self):
        s = AdaptiveSizer(target_risk_pct=2.0)
        # ATR = 4% of price, target = 2% -> scale = 0.5
        scale = s._volatility_scale(1000, 40)
        assert 0.49 < scale < 0.51

    def test_zero_atr_uses_default(self):
        s = AdaptiveSizer(target_risk_pct=2.0)
        scale = s._volatility_scale(1000, 0)
        # Default ATR = 2% of price = target -> 1.0
        assert scale == 1.0


class TestDrawdownBrake:
    def test_no_drawdown_full_scale(self):
        s = AdaptiveSizer(max_drawdown_limit=10.0)
        assert s._drawdown_brake(0.0) == 1.0

    def test_small_drawdown_full_scale(self):
        s = AdaptiveSizer(max_drawdown_limit=10.0)
        assert s._drawdown_brake(1.5) == 1.0

    def test_moderate_drawdown_reduces(self):
        s = AdaptiveSizer(max_drawdown_limit=10.0)
        scale = s._drawdown_brake(6.0)
        assert 0.1 < scale < 1.0

    def test_max_drawdown_floor(self):
        s = AdaptiveSizer(max_drawdown_limit=10.0)
        scale = s._drawdown_brake(10.0)
        assert scale == pytest.approx(0.1)

    def test_beyond_max_drawdown_floor(self):
        s = AdaptiveSizer(max_drawdown_limit=10.0)
        scale = s._drawdown_brake(15.0)
        assert scale == pytest.approx(0.1)

    def test_linear_reduction(self):
        s = AdaptiveSizer(max_drawdown_limit=10.0)
        # Midpoint: dd=6.0 -> progress = (6-2)/(10-2) = 0.5 -> 1.0 - 0.5*0.9 = 0.55
        scale = s._drawdown_brake(6.0)
        assert scale == pytest.approx(0.55)


class TestPositionTracking:
    def test_sizer_returns_zero_at_max_position(self):
        sizer = AdaptiveSizer(base_capital=1000.0)
        qty = sizer.compute(price=100.0, max_position_size=5, current_position=5)
        assert qty == 0

    def test_sizer_reduces_qty_by_existing_position(self):
        sizer = AdaptiveSizer(base_capital=1000.0)
        qty_fresh = sizer.compute(price=100.0, max_position_size=5, current_position=0)
        qty_holding = sizer.compute(price=100.0, max_position_size=5, current_position=3)
        assert qty_holding <= qty_fresh
        assert qty_holding <= 2  # max_position_size(5) - current(3)


class TestAdaptiveSizerIntegration:
    def test_drawdown_reduces_position(self):
        """More drawdown = fewer shares."""
        s = AdaptiveSizer(base_capital=1_000_000, max_drawdown_limit=10.0)
        qty_normal = s.compute(price=1000, atr=20, win_rate=0.55, avg_win=2000, avg_loss=1500, current_drawdown_pct=0)
        qty_stressed = s.compute(price=1000, atr=20, win_rate=0.55, avg_win=2000, avg_loss=1500, current_drawdown_pct=8)
        assert qty_stressed < qty_normal

    def test_high_atr_reduces_position(self):
        """Higher volatility = fewer shares."""
        s = AdaptiveSizer(base_capital=1_000_000)
        qty_low_vol = s.compute(price=1000, atr=10, win_rate=0.55, avg_win=2000, avg_loss=1500)
        qty_high_vol = s.compute(price=1000, atr=50, win_rate=0.55, avg_win=2000, avg_loss=1500)
        assert qty_high_vol < qty_low_vol

"""Tests for advanced position sizing in PositionManager."""
from __future__ import annotations

import pytest

from src.positions.position_manager import PositionManager


class TestSimpleSizing:
    def test_default_sizing(self) -> None:
        pm = PositionManager("s1", max_position_size=100, risk_budget=50_000)
        qty = pm.calculate_quantity("NSE:REL", price=1000.0)
        # 50_000 / 1000 = 50
        assert qty == 50

    def test_zero_price(self) -> None:
        pm = PositionManager("s1")
        assert pm.calculate_quantity("X", 0.0) == 0

    def test_respects_max_position_size(self) -> None:
        pm = PositionManager("s1", max_position_size=10, risk_budget=1_000_000)
        qty = pm.calculate_quantity("X", price=100.0)
        assert qty == 10


class TestFixedFractionalSizing:
    def test_fixed_fractional(self) -> None:
        pm = PositionManager(
            "s1", max_position_size=1000, risk_budget=100_000,
            sizing_method="fixed_fractional",
            sizing_params={"risk_pct": 1.0, "stop_distance": 50.0},
        )
        qty = pm.calculate_quantity("X", price=1000.0)
        # fixed_fractional(100_000, 1.0, 50.0) = 100_000 * 0.01 / 50 = 20
        assert qty == 20

    def test_fixed_fractional_with_atr(self) -> None:
        pm = PositionManager(
            "s1", max_position_size=1000, risk_budget=100_000,
            sizing_method="fixed_fractional",
            sizing_params={"risk_pct": 1.0, "stop_distance": 50.0},
        )
        # ATR > 0 overrides stop_distance: stop_distance = atr * 2 = 20
        qty = pm.calculate_quantity("X", price=1000.0, atr=10.0)
        # fixed_fractional(100_000, 1.0, 20.0) = 1000 / 20 = 50
        assert qty == 50


class TestKellySizing:
    def test_kelly_default_no_history(self) -> None:
        pm = PositionManager(
            "s1", max_position_size=100, risk_budget=50_000,
            sizing_method="kelly",
        )
        # With no trade history: win_rate=0.5, avg_win=1, avg_loss=1
        # Kelly fraction = (0.5 * 1 - 0.5 * 1) / 1 = 0 (break-even)
        qty = pm.calculate_quantity("X", price=1000.0)
        # fraction * budget / price -> small or 0
        assert qty >= 0

    def test_kelly_with_history(self) -> None:
        pm = PositionManager(
            "s1", max_position_size=100, risk_budget=50_000,
            sizing_method="kelly",
        )
        # Simulate good win rate
        for _ in range(7):
            pm.record_trade_result(100.0)
        for _ in range(3):
            pm.record_trade_result(-50.0)
        # win_rate=0.7, avg_win=100, avg_loss=50
        qty = pm.calculate_quantity("X", price=1000.0)
        assert qty > 0

    def test_half_kelly(self) -> None:
        pm = PositionManager(
            "s1", max_position_size=100, risk_budget=50_000,
            sizing_method="half_kelly",
        )
        for _ in range(7):
            pm.record_trade_result(100.0)
        for _ in range(3):
            pm.record_trade_result(-50.0)
        qty_half = pm.calculate_quantity("X", price=1000.0)

        pm2 = PositionManager(
            "s2", max_position_size=100, risk_budget=50_000,
            sizing_method="kelly",
        )
        for _ in range(7):
            pm2.record_trade_result(100.0)
        for _ in range(3):
            pm2.record_trade_result(-50.0)
        qty_full = pm2.calculate_quantity("X", price=1000.0)

        # Half Kelly should be <= full Kelly
        assert qty_half <= qty_full


class TestVolatilityAdjustedSizing:
    def test_volatility_with_atr(self) -> None:
        pm = PositionManager(
            "s1", max_position_size=1000, risk_budget=100_000,
            sizing_method="volatility_adjusted",
            sizing_params={"risk_per_trade": 500.0},
        )
        # volatility_adjusted uses 2*ATR as stop: stop=20, 500/20=25
        qty = pm.calculate_quantity("X", price=1000.0, atr=10.0)
        assert qty == 25

    def test_volatility_no_atr_fallback(self) -> None:
        pm = PositionManager(
            "s1", max_position_size=1000, risk_budget=100_000,
            sizing_method="volatility_adjusted",
        )
        # No ATR -> fallback to simple: 100_000 / 1000 = 100
        qty = pm.calculate_quantity("X", price=1000.0, atr=0.0)
        assert qty == 100


class TestRecordTradeResult:
    def test_record_wins_and_losses(self) -> None:
        pm = PositionManager("s1")
        pm.record_trade_result(100.0)
        pm.record_trade_result(-50.0)
        pm.record_trade_result(200.0)
        assert pm._win_count == 2
        assert pm._loss_count == 1
        assert pm._total_wins == 300.0
        assert pm._total_losses == 50.0
        assert pm._win_rate == pytest.approx(2 / 3)

    def test_zero_pnl_not_counted(self) -> None:
        pm = PositionManager("s1")
        pm.record_trade_result(0.0)
        assert pm._win_count == 0
        assert pm._loss_count == 0

"""Tests for RealMoneyGuard safety layer."""

from __future__ import annotations

from src.risk.real_money_guard import GuardResult, RealMoneyGuard


class TestRealMoneyGuard:
    """RealMoneyGuard must block unsafe real-money orders."""

    def test_blocks_without_track_record(self) -> None:
        guard = RealMoneyGuard(enabled=True, min_profitable_days=20)
        result = guard.check(
            profitable_days=10,
            walk_forward_sharpe=1.0,
            daily_loss=0.0,
            capital=1000.0,
            current_positions=0,
            expected_return_pct=0.5,
        )
        assert result.approved is False
        assert "track record" in result.reason.lower()

    def test_daily_loss_triggers_kill(self) -> None:
        guard = RealMoneyGuard(enabled=True, max_daily_loss_pct=5.0)
        # -60 on 1000 capital = 6% loss
        result = guard.check(
            profitable_days=30,
            walk_forward_sharpe=1.0,
            daily_loss=-60.0,
            capital=1000.0,
            current_positions=0,
            expected_return_pct=0.5,
        )
        assert result.approved is False
        assert "daily loss" in result.reason.lower()

    def test_cost_check(self) -> None:
        guard = RealMoneyGuard(enabled=True, min_expected_return_pct=0.15)
        result = guard.check(
            profitable_days=30,
            walk_forward_sharpe=1.0,
            daily_loss=0.0,
            capital=1000.0,
            current_positions=0,
            expected_return_pct=0.08,
        )
        assert result.approved is False
        assert "return" in result.reason.lower() or "cost" in result.reason.lower()

    def test_disabled_by_default(self) -> None:
        guard = RealMoneyGuard(enabled=False)
        # All bad values — should still pass through
        result = guard.check(
            profitable_days=0,
            walk_forward_sharpe=0.0,
            daily_loss=-999.0,
            capital=100.0,
            current_positions=99,
            expected_return_pct=0.0,
            meta_confidence=0.0,
        )
        assert result.approved is True
        assert "passthrough" in result.reason.lower()

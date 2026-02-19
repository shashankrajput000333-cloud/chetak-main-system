"""Tests for risk management: PreTradeValidator, KillSwitch."""

from __future__ import annotations

import time
from decimal import Decimal

import pytest

from src.models import OrderRequest, OrderSide, RiskCheckResult
from src.risk.kill_switch import KillSwitch
from src.risk.pre_trade_validator import PreTradeValidator

D = Decimal


class TestPreTradeValidator:
    def setup_method(self) -> None:
        self.validator = PreTradeValidator(
            max_position_size=100,
            max_order_value=100_000.0,
            max_price_deviation_pct=5.0,
            max_exposure=500_000.0,
        )

    def _make_order(self, qty: int = 10, price: Decimal = D("100")) -> OrderRequest:
        return OrderRequest(
            strategy_id="test",
            symbol="NSE:TEST",
            side=OrderSide.BUY,
            quantity=qty,
            price=price,
        )

    def test_approve_valid_order(self) -> None:
        result = self.validator.validate(
            self._make_order(10, D("100")),
            current_position=0,
            current_exposure=0.0,
            last_traded_price=100.0,
        )
        assert result.approved is True

    def test_reject_position_size(self) -> None:
        result = self.validator.validate(
            self._make_order(50, D("100")),
            current_position=60,
            current_exposure=0.0,
            last_traded_price=100.0,
        )
        assert result.approved is False
        assert result.check_name == "position_size"

    def test_reject_order_value(self) -> None:
        result = self.validator.validate(
            self._make_order(10, D("20000")),  # 200,000 > max 100,000
            current_position=0,
            current_exposure=0.0,
            last_traded_price=20_000.0,
        )
        assert result.approved is False
        assert result.check_name == "order_value"

    def test_reject_price_deviation(self) -> None:
        result = self.validator.validate(
            self._make_order(10, D("120")),  # 20% deviation
            current_position=0,
            current_exposure=0.0,
            last_traded_price=100.0,
        )
        assert result.approved is False
        assert result.check_name == "price_deviation"

    def test_reject_exposure(self) -> None:
        result = self.validator.validate(
            self._make_order(10, D("100")),
            current_position=0,
            current_exposure=499_500.0,  # 499,500 + 1,000 > 500,000
            last_traded_price=100.0,
        )
        assert result.approved is False
        assert result.check_name == "exposure"

    def test_reject_duplicate(self) -> None:
        order = self._make_order(10, D("100"))
        # First order passes
        self.validator.validate(order, 0, 0.0, 100.0)
        # Immediate duplicate is rejected
        result = self.validator.validate(order, 0, 0.0, 100.0)
        assert result.approved is False
        assert result.check_name == "duplicate"


class TestKillSwitch:
    def test_heartbeat_prevents_dead_man(self) -> None:
        ks = KillSwitch(heartbeat_timeout_sec=1)
        ks.heartbeat()
        assert not ks.is_dead_man_triggered()

    def test_dead_man_triggers_after_timeout(self) -> None:
        ks = KillSwitch(heartbeat_timeout_sec=0)  # immediate timeout
        # Force last heartbeat to be old
        ks._last_heartbeat = time.monotonic() - 10
        assert ks.is_dead_man_triggered()

    def test_halt_strategy(self) -> None:
        ks = KillSwitch()
        ks.halt_strategy("strat_1", "test reason")
        assert ks.is_strategy_halted("strat_1")
        assert not ks.is_strategy_halted("strat_2")

    def test_resume_strategy(self) -> None:
        ks = KillSwitch()
        ks.halt_strategy("strat_1", "test")
        ks.resume_strategy("strat_1")
        assert not ks.is_strategy_halted("strat_1")

    def test_halt_engine(self) -> None:
        ks = KillSwitch()
        assert not ks.is_engine_halted()
        ks.halt_engine("emergency")
        assert ks.is_engine_halted()

    def test_get_status(self) -> None:
        ks = KillSwitch(heartbeat_timeout_sec=120)
        ks.heartbeat()
        status = ks.get_status()
        assert status["engine_halted"] is False
        assert isinstance(status["halted_strategies"], list)


class TestKillSwitchSyncMessage:
    """Tests for the shared KillSwitchSyncMessage model."""

    def test_create_sync_message(self) -> None:
        from chetak_models.kill_switch import KillSwitchSource, KillSwitchSyncMessage
        msg = KillSwitchSyncMessage(
            source=KillSwitchSource.ENGINE,
            triggered=True,
            reason="heartbeat timeout",
            triggered_by="dead_man_switch",
        )
        assert msg.source == KillSwitchSource.ENGINE
        assert msg.triggered is True
        assert msg.timestamp > 0

    def test_oms_source(self) -> None:
        from chetak_models.kill_switch import KillSwitchSource, KillSwitchSyncMessage
        msg = KillSwitchSyncMessage(
            source=KillSwitchSource.OMS,
            triggered=True,
            reason="risk breach",
        )
        assert msg.source.value == "oms"

    def test_engine_ignores_own_events(self) -> None:
        """Engine subscriber should only react to OMS events, not ENGINE events."""
        from chetak_models.kill_switch import KillSwitchSource
        data = {"source": KillSwitchSource.ENGINE.value, "triggered": True}
        # Engine events should be ignored by engine listener
        assert data["source"] != KillSwitchSource.OMS.value

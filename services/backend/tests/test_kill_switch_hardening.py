"""Hardening tests for kill switch edge cases.

Covers:
  - Kill switch blocks orders during activation
  - Kill switch reset allows new orders
  - on_state_change callback fires on trigger and reset
  - DailyLossGuard rejects independently of kill switch state
"""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest
from src.oms.gateway import LocalOMSGateway
from src.oms.guards.kill_switch import KillSwitchState

D = Decimal


def _buy(symbol: str = "NSE:RELIANCE-EQ", qty: int = 10) -> OrderRequest:
    """Build a simple BUY market order for testing."""
    return OrderRequest(
        strategy_id="test-strat",
        symbol=symbol,
        side=OrderSide.BUY,
        quantity=qty,
        price=D("2500"),
        order_type=OrderType.MARKET,
        algo_id="ALGO_001",
    )


@pytest.fixture()
def gateway():
    return LocalOMSGateway()


class TestKillSwitchHardening:
    """Edge-case tests for the kill switch guard in the OMS gateway."""

    async def test_kill_switch_blocks_during_activation(self, gateway) -> None:
        """Orders submitted DURING kill switch activation are rejected."""
        ack1 = await gateway.submit_order(_buy("NSE:TCS-EQ"))
        assert ack1.status == "accepted"

        gateway._kill_switch.trigger(triggered_by="test", reason="test halt")

        ack2 = await gateway.submit_order(_buy("NSE:INFY-EQ"))
        assert ack2.status == "rejected"
        assert "Kill switch" in ack2.reason

    async def test_kill_switch_reset_allows_new_orders(self, gateway) -> None:
        """After reset, new orders are accepted again."""
        gateway._kill_switch.trigger(triggered_by="test", reason="test halt")

        ack1 = await gateway.submit_order(_buy())
        assert ack1.status == "rejected"

        gateway._kill_switch.reset(reset_by="test", reason="clear")

        ack2 = await gateway.submit_order(_buy("NSE:SBIN-EQ"))
        assert ack2.status == "accepted"

    async def test_kill_switch_state_callback_fires(self, gateway) -> None:
        """on_state_change callback is invoked on both trigger and reset."""
        callback_calls: list[tuple] = []
        gateway._kill_switch._on_state_change = (
            lambda state, by, reason: callback_calls.append((state, by, reason))
        )

        gateway._kill_switch.trigger(triggered_by="operator", reason="risk breach")
        gateway._kill_switch.reset(reset_by="operator", reason="all clear")

        assert len(callback_calls) == 2
        # First call: trigger
        assert callback_calls[0][0] == KillSwitchState.TRIGGERED
        assert callback_calls[0][1] == "operator"
        assert callback_calls[0][2] == "risk breach"
        # Second call: reset (state returns to ARMED)
        assert callback_calls[1][0] == KillSwitchState.ARMED
        assert callback_calls[1][1] == "operator"
        assert callback_calls[1][2] == "all clear"

    async def test_daily_loss_guard_rejects_independently_of_kill_switch(
        self, gateway
    ) -> None:
        """DailyLossGuard rejects when daily loss exceeds limit, even when
        kill switch is NOT active (defense-in-depth)."""
        # Wire a mock RedisManager that returns a large daily loss
        mock_redis = AsyncMock()
        mock_redis.get = AsyncMock(return_value="-60000")
        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(return_value=mock_redis)
        gateway.set_redis_manager(mock_mgr)

        # Kill switch is NOT triggered -- guard should still reject
        assert not gateway._kill_switch.is_active

        ack = await gateway.submit_order(_buy())
        assert ack.status == "rejected"
        assert "loss" in ack.reason.lower() or "daily" in ack.reason.lower()

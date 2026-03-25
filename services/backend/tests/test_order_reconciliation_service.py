"""Tests for OrderReconciliationService -- cancel, kill switch, reconciliation."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest
from src.oms.models import ManagedOrder, OrderStatus
from src.oms.services.order_reconciliation import OrderReconciliationService


def _make_order(
    order_id: str = "ord-1",
    status: OrderStatus = OrderStatus.SUBMITTED,
    qty: int = 10,
    symbol: str = "NSE:RELIANCE",
    side: OrderSide = OrderSide.BUY,
) -> ManagedOrder:
    req = OrderRequest(
        strategy_id="test",
        symbol=symbol,
        side=side,
        quantity=qty,
        price=Decimal("2500"),
        order_type=OrderType.MARKET,
    )
    managed = ManagedOrder(order_id=order_id, request=req)
    managed.status = status
    return managed


@pytest.fixture
def service() -> OrderReconciliationService:
    """OrderReconciliationService with mocked dependencies."""
    svc = OrderReconciliationService()
    svc._lifecycle = MagicMock()
    svc._lifecycle.transition = AsyncMock()
    svc._kill_switch = MagicMock()
    svc._kill_switch.trigger = MagicMock()
    svc._kill_switch.reset = MagicMock()
    svc._router = MagicMock()
    svc._router.cancel_broker_order = AsyncMock(return_value=True)
    svc._router.connected_brokers = ["fyers"]
    return svc


class TestCancelOrder:
    @pytest.mark.asyncio
    async def test_cancel_existing_order(self, service: OrderReconciliationService) -> None:
        """Cancelling an existing order transitions to CANCELLED."""
        managed = _make_order()
        service._orders["ord-1"] = managed

        ack = await service.cancel_order("ord-1", "eod")

        assert ack.status == "cancelled"
        assert managed.status == OrderStatus.CANCELLED
        service._lifecycle.transition.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_order(self, service: OrderReconciliationService) -> None:
        """Cancelling a nonexistent order returns rejected ack."""
        ack = await service.cancel_order("not-exists")

        assert ack.status == "rejected"
        assert "not found" in ack.reason

    @pytest.mark.asyncio
    async def test_cancel_calls_broker_when_mapped(self, service: OrderReconciliationService) -> None:
        """Cancel delegates to broker when order has broker mapping."""
        managed = _make_order()
        managed.broker_order_id = "BRK-123"
        service._orders["ord-1"] = managed
        service._broker_map["ord-1"] = "fyers"

        ack = await service.cancel_order("ord-1", "manual")

        assert ack.status == "cancelled"
        service._router.cancel_broker_order.assert_awaited_once_with("fyers", "BRK-123")

    @pytest.mark.asyncio
    async def test_cancel_rejected_when_broker_fails(self, service: OrderReconciliationService) -> None:
        """Cancel returns rejected if broker cancel fails."""
        managed = _make_order()
        managed.broker_order_id = "BRK-123"
        service._orders["ord-1"] = managed
        service._broker_map["ord-1"] = "fyers"
        service._router.cancel_broker_order = AsyncMock(return_value=False)

        ack = await service.cancel_order("ord-1", "manual")

        assert ack.status == "rejected"
        assert "broker cancel failed" in ack.reason


class TestKillSwitch:
    @pytest.mark.asyncio
    async def test_activate_cancels_open_orders(self, service: OrderReconciliationService) -> None:
        """Kill switch activation cancels all open orders."""
        service._orders["o1"] = _make_order("o1", OrderStatus.SUBMITTED)
        service._orders["o2"] = _make_order("o2", OrderStatus.PARTIAL)

        count = await service.activate_kill_switch("admin", "test")

        assert count >= 2
        service._kill_switch.trigger.assert_called_once()

    @pytest.mark.asyncio
    async def test_activate_sets_and_clears_fill_fence(self, service: OrderReconciliationService) -> None:
        """Kill switch sets _kill_switch_cancelling during cancel, clears after."""
        service._orders["o1"] = _make_order("o1", OrderStatus.SUBMITTED)

        # After activation completes, fill fence should be cleared
        await service.activate_kill_switch("admin", "fence-test")

        assert service._kill_switch_cancelling is False

    @pytest.mark.asyncio
    async def test_activate_ignores_filled_orders(self, service: OrderReconciliationService) -> None:
        """Kill switch does not try to cancel already-filled orders."""
        service._orders["o1"] = _make_order("o1", OrderStatus.FILLED)
        service._orders["o2"] = _make_order("o2", OrderStatus.CANCELLED)

        count = await service.activate_kill_switch("admin", "no-ops")

        assert count == 0

    @pytest.mark.asyncio
    async def test_deactivate_resets_kill_switch(self, service: OrderReconciliationService) -> None:
        """Deactivation calls kill_switch.reset()."""
        await service.deactivate_kill_switch("admin", "resume trading")

        service._kill_switch.reset.assert_called_once_with("admin", "resume trading")


class TestReconciliation:
    @pytest.mark.asyncio
    async def test_run_reconciliation_delegates_to_engine(self, service: OrderReconciliationService) -> None:
        """Reconciliation fetches broker data and delegates to engine."""
        # Set up reconciliation engine mock
        mock_report = MagicMock()
        mock_report.brokers_checked = ["fyers"]
        service._reconciliation = MagicMock()
        service._reconciliation.run_full_reconciliation = AsyncMock(return_value=mock_report)

        # Add a filled order for OMS position building
        filled = _make_order("o-filled", OrderStatus.FILLED, side=OrderSide.BUY)
        service._orders["o-filled"] = filled

        # Mock broker position/order fetching
        mock_pos = MagicMock()
        mock_pos.symbol = "NSE:RELIANCE"
        mock_pos.quantity = 10
        mock_pos.avg_price = 2500.0
        mock_pos.pnl = 100.0
        service._router.get_broker_positions = AsyncMock(return_value=[mock_pos])
        service._router.get_broker_order_status = AsyncMock(return_value="completed")

        report = await service.run_reconciliation()

        assert report is mock_report
        service._reconciliation.run_full_reconciliation.assert_awaited_once()

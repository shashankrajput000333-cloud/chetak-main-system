"""Tests for OrderFillService -- fill recording + state transitions."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.models import ManagedOrder, OrderStatus
from src.oms.services.order_fill import OrderFillService


def _make_order(
    order_id: str = "ord-1",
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
    managed.status = OrderStatus.SUBMITTED
    return managed


@pytest.fixture
def service() -> OrderFillService:
    """OrderFillService with mocked dependencies."""
    svc = OrderFillService()
    svc._fill_tracker = MagicMock()
    svc._fill_tracker.record_fill = AsyncMock()
    svc._lifecycle = MagicMock()
    svc._lifecycle.transition = AsyncMock()
    return svc


class TestFillRecording:
    @pytest.mark.asyncio
    async def test_partial_fill_transitions_status(self, service: OrderFillService) -> None:
        """Filling less than full qty transitions to PARTIAL."""
        managed = _make_order(qty=10)
        service._orders["ord-1"] = managed

        await service.record_fill("ord-1", 5, Decimal("2500"))

        assert managed.status == OrderStatus.PARTIAL
        assert managed.filled_qty == 5

    @pytest.mark.asyncio
    async def test_full_fill_transitions_to_filled(self, service: OrderFillService) -> None:
        """Filling entire qty transitions to FILLED."""
        managed = _make_order(qty=10)
        service._orders["ord-1"] = managed

        await service.record_fill("ord-1", 10, Decimal("2500"))

        assert managed.status == OrderStatus.FILLED
        assert managed.filled_qty == 10

    @pytest.mark.asyncio
    async def test_two_partial_fills_to_filled(self, service: OrderFillService) -> None:
        """Two partial fills summing to full qty transition SUBMITTED -> PARTIAL -> FILLED."""
        managed = _make_order(qty=10)
        service._orders["ord-1"] = managed

        await service.record_fill("ord-1", 4, Decimal("2500"))
        assert managed.status == OrderStatus.PARTIAL

        await service.record_fill("ord-1", 6, Decimal("2500"))
        assert managed.status == OrderStatus.FILLED
        assert managed.filled_qty == 10

    @pytest.mark.asyncio
    async def test_avg_fill_price_weighted(self, service: OrderFillService) -> None:
        """Average fill price is volume-weighted across fills."""
        managed = _make_order(qty=10)
        service._orders["ord-1"] = managed

        await service.record_fill("ord-1", 4, Decimal("2500"))
        await service.record_fill("ord-1", 6, Decimal("2600"))

        # (4*2500 + 6*2600) / 10 = (10000 + 15600) / 10 = 2560
        assert managed.avg_fill_price == Decimal("2560")


class TestKillSwitchFence:
    @pytest.mark.asyncio
    async def test_fill_rejected_during_kill_switch_cancelling(self) -> None:
        """Fills are rejected when _kill_switch_cancelling flag is True."""
        svc = OrderFillService()
        svc._kill_switch_cancelling = True
        managed = _make_order()
        svc._orders["ord-1"] = managed

        await svc.record_fill("ord-1", 5, Decimal("2500"))

        assert managed.status == OrderStatus.SUBMITTED  # unchanged
        assert managed.filled_qty == 0

    @pytest.mark.asyncio
    async def test_fill_rejected_when_kill_switch_triggered(self) -> None:
        """Fills are rejected when kill switch state is TRIGGERED."""
        from src.oms.guards.kill_switch import KillSwitchState

        svc = OrderFillService()
        svc._kill_switch = MagicMock()
        svc._kill_switch.state = KillSwitchState.TRIGGERED
        managed = _make_order()
        svc._orders["ord-1"] = managed

        await svc.record_fill("ord-1", 5, Decimal("2500"))

        assert managed.status == OrderStatus.SUBMITTED  # unchanged
        assert managed.filled_qty == 0


class TestMarginSimulator:
    @pytest.mark.asyncio
    async def test_margin_simulator_updated_on_fill(self, service: OrderFillService) -> None:
        """MarginSimulator.update_position called with correct args on fill."""
        managed = _make_order(side=OrderSide.BUY)
        service._orders["ord-1"] = managed
        service._margin_simulator = MagicMock()
        service._margin_simulator.update_position = MagicMock()

        await service.record_fill("ord-1", 10, Decimal("2500"))

        service._margin_simulator.update_position.assert_called_once_with(
            "NSE:RELIANCE",
            10,  # filled_qty * 1 (BUY)
            float(Decimal("2500")),
        )

    @pytest.mark.asyncio
    async def test_margin_simulator_sell_negative_qty(self, service: OrderFillService) -> None:
        """SELL orders produce negative qty for margin simulator."""
        managed = _make_order(side=OrderSide.SELL)
        service._orders["ord-1"] = managed
        service._margin_simulator = MagicMock()
        service._margin_simulator.update_position = MagicMock()

        await service.record_fill("ord-1", 10, Decimal("2500"))

        service._margin_simulator.update_position.assert_called_once_with(
            "NSE:RELIANCE",
            -10,  # filled_qty * -1 (SELL)
            float(Decimal("2500")),
        )


class TestMissingOrder:
    @pytest.mark.asyncio
    async def test_fill_for_unknown_order_is_noop(self, service: OrderFillService) -> None:
        """Fill for non-existent order ID does nothing (no crash)."""
        await service.record_fill("nonexistent", 5, Decimal("2500"))
        # No exception raised


class TestFloatConversion:
    @pytest.mark.asyncio
    async def test_float_fill_price_converted_to_decimal(self, service: OrderFillService) -> None:
        """Float fill_price is safely converted to Decimal."""
        managed = _make_order(qty=10)
        service._orders["ord-1"] = managed

        await service.record_fill("ord-1", 10, 2500.50)  # float, not Decimal

        assert managed.avg_fill_price == Decimal("2500.50")
        assert managed.status == OrderStatus.FILLED

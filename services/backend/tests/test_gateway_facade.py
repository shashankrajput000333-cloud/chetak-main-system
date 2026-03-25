"""Tests for refactored gateway thin facade -- backward compatibility.

Verifies that the facade delegates correctly to the 3 SRP services
and that shared state, attribute propagation, and the public API
all work as expected.
"""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.gateway import LocalOMSGateway
from src.oms.services import (
    OrderFillService,
    OrderReconciliationService,
    OrderSubmissionService,
)


def _req(
    symbol: str = "NSE:RELIANCE",
    qty: int = 10,
    strategy_id: str = "test",
    idem_key: str = "",
) -> OrderRequest:
    return OrderRequest(
        strategy_id=strategy_id,
        symbol=symbol,
        side=OrderSide.BUY,
        quantity=qty,
        price=Decimal("2500"),
        order_type=OrderType.MARKET,
        idempotency_key=idem_key,
    )


class TestGatewayFacade:
    """Core facade delegation tests."""

    @pytest.mark.asyncio
    async def test_submit_order_delegates(self) -> None:
        gw = LocalOMSGateway()
        ack = await gw.submit_order(_req())
        assert ack.status == "accepted"
        assert gw.total_orders == 1

    @pytest.mark.asyncio
    async def test_cancel_order_delegates(self) -> None:
        gw = LocalOMSGateway()
        await gw.submit_order(_req())
        oid = next(iter(gw._orders))
        cancel_ack = await gw.cancel_order(oid, "test")
        assert cancel_ack.status == "cancelled"

    @pytest.mark.asyncio
    async def test_record_fill_delegates(self) -> None:
        gw = LocalOMSGateway()
        ack = await gw.submit_order(_req())
        await gw.record_fill(ack.order_id, 5, 2500.0)
        managed = gw.get_order(ack.order_id)
        assert managed is not None
        assert managed.filled_qty == 5
        assert isinstance(managed.avg_fill_price, Decimal)

    def test_properties_still_work(self) -> None:
        gw = LocalOMSGateway()
        assert gw.total_orders == 0
        assert gw.kill_switch is not None
        assert gw.reconciliation is not None

    def test_get_order_returns_none_for_unknown(self) -> None:
        gw = LocalOMSGateway()
        assert gw.get_order("nonexistent") is None


class TestSharedState:
    """Verify that services share the same dict instances as the gateway."""

    def test_orders_dict_shared(self) -> None:
        gw = LocalOMSGateway()
        assert gw._submission_service._orders is gw._orders
        assert gw._fill_service._orders is gw._orders
        assert gw._reconciliation_service._orders is gw._orders

    def test_broker_map_shared(self) -> None:
        gw = LocalOMSGateway()
        assert gw._submission_service._broker_map is gw._broker_map
        assert gw._reconciliation_service._broker_map is gw._broker_map

    def test_idempotency_map_shared(self) -> None:
        gw = LocalOMSGateway()
        assert gw._submission_service._idempotency_map is gw._idempotency_map

    def test_kill_switch_shared(self) -> None:
        gw = LocalOMSGateway()
        assert gw._fill_service._kill_switch is gw._kill_switch
        assert gw._reconciliation_service._kill_switch is gw._kill_switch


class TestConfigure:
    """Verify configure() wires all 3 services."""

    def test_configure_wires_all_services(self) -> None:
        gw = LocalOMSGateway()
        router = MagicMock()
        lifecycle = MagicMock()
        fill_tracker = MagicMock()
        gw.configure(
            router=router,
            lifecycle=lifecycle,
            fill_tracker=fill_tracker,
        )
        assert gw._submission_service._router is router
        assert gw._fill_service._fill_tracker is fill_tracker
        assert gw._reconciliation_service._router is router

    def test_set_redis_manager_propagates(self) -> None:
        gw = LocalOMSGateway()
        rm = MagicMock()
        gw.set_redis_manager(rm)
        assert gw._redis_manager is rm
        assert gw._submission_service._redis_manager is rm

    def test_set_outbox_publisher_propagates(self) -> None:
        gw = LocalOMSGateway()
        op = MagicMock()
        gw.set_outbox_publisher(op)
        assert gw._outbox_publisher is op
        assert gw._submission_service._outbox_publisher is op


class TestAttributePropagation:
    """Verify that direct attribute assignment propagates to services."""

    def test_algo_validator_propagates_to_adapter(self) -> None:
        gw = LocalOMSGateway()
        mock_val = MagicMock()
        gw._algo_validator = mock_val
        assert gw._algo_id_adapter._validator is mock_val

    def test_outbox_publisher_propagates_to_submission(self) -> None:
        gw = LocalOMSGateway()
        mock_outbox = MagicMock()
        gw._outbox_publisher = mock_outbox
        assert gw._submission_service._outbox_publisher is mock_outbox

    def test_event_publisher_propagates_to_submission(self) -> None:
        gw = LocalOMSGateway()
        mock_ep = MagicMock()
        gw._event_publisher = mock_ep
        assert gw._submission_service._event_publisher is mock_ep

    def test_broker_rate_limiter_propagates_to_adapter(self) -> None:
        gw = LocalOMSGateway()
        mock_brl = MagicMock()
        gw._broker_rate_limiter = mock_brl
        assert gw._brl_adapter._limiter is mock_brl

    def test_fill_tracker_propagates_to_fill_service(self) -> None:
        gw = LocalOMSGateway()
        mock_ft = MagicMock()
        gw._fill_tracker = mock_ft
        assert gw._fill_service._fill_tracker is mock_ft


class TestServiceTypes:
    """Verify that services are the correct types."""

    def test_services_are_correct_types(self) -> None:
        gw = LocalOMSGateway()
        assert isinstance(gw._submission_service, OrderSubmissionService)
        assert isinstance(gw._fill_service, OrderFillService)
        assert isinstance(
            gw._reconciliation_service, OrderReconciliationService,
        )


class TestResetDaily:
    """Verify daily reset chains correctly."""

    def test_reset_daily_clears_idempotency(self) -> None:
        gw = LocalOMSGateway()
        gw._idempotency_map["test"] = ("oid", 0.0)
        gw.reset_daily()
        assert len(gw._idempotency_map) == 0

    def test_reset_daily_chains_risk_layer3(self) -> None:
        gw = LocalOMSGateway()
        gw._risk_layer3._daily_count = 5
        gw.reset_daily()
        assert gw._risk_layer3._daily_count == 0

    def test_reset_daily_chains_fill_tracker(self) -> None:
        gw = LocalOMSGateway()
        mock_ft = MagicMock()
        gw._fill_tracker = mock_ft
        gw.reset_daily()
        mock_ft.reset_daily.assert_called_once()

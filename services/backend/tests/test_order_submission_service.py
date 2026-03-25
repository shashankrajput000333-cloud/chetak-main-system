"""Tests for OrderSubmissionService -- guard pipeline + order creation + routing."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest
from src.oms.services.order_submission import OrderSubmissionService


def _req(**kw) -> OrderRequest:
    defaults = dict(
        strategy_id="test",
        symbol="NSE:RELIANCE",
        side=OrderSide.BUY,
        quantity=10,
        price=Decimal("2500"),
        order_type=OrderType.MARKET,
    )
    defaults.update(kw)
    return OrderRequest(**defaults)


@pytest.fixture
def service() -> OrderSubmissionService:
    """OrderSubmissionService with mocked dependencies."""
    svc = OrderSubmissionService()
    svc._router = MagicMock()
    svc._router.connected_brokers = ["fyers"]
    svc._lifecycle = MagicMock()
    svc._lifecycle.transition = AsyncMock()
    return svc


class TestOrderSubmission:
    @pytest.mark.asyncio
    async def test_submit_no_guards_creates_order(self, service: OrderSubmissionService) -> None:
        """With empty pipeline, order should be created and accepted."""
        service._router = None  # No broker -- paper mode
        ack = await service.submit_order(_req())
        assert ack.status == "accepted"
        assert service.total_orders == 1

    @pytest.mark.asyncio
    async def test_guard_rejection_does_not_create_order(self, service: OrderSubmissionService) -> None:
        """If pipeline rejects, no ManagedOrder should exist."""
        from src.oms.guards.adapters import QuantityAdapter
        from src.oms.guards.protocol import GuardPipeline

        service._guard_pipeline = GuardPipeline([QuantityAdapter()])
        ack = await service.submit_order(_req(quantity=0))
        assert ack.status == "rejected"
        assert service.total_orders == 0

    @pytest.mark.asyncio
    async def test_idempotency_key_registered(self, service: OrderSubmissionService) -> None:
        """Idempotency key should be stored after successful submission."""
        service._router = None
        req = _req()
        # OrderRequest is frozen, so use object.__setattr__ to add idempotency_key
        object.__setattr__(req, "idempotency_key", "unique-key-1")
        await service.submit_order(req)
        assert "unique-key-1" in service._idempotency_map

    @pytest.mark.asyncio
    async def test_daily_count_incremented_after_guards_pass(self, service: OrderSubmissionService) -> None:
        """RiskLayer3 daily count should increment after all guards pass."""
        service._router = None
        service._risk_layer3 = MagicMock(_daily_count=0)
        await service.submit_order(_req())
        assert service._risk_layer3._daily_count == 1

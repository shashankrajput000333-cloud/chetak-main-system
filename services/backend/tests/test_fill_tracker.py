"""Tests for FillTracker — overfill rejection (M-05)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest
from src.oms.lifecycle.fill_tracker import FillTracker
from src.oms.models import ManagedOrder


D = Decimal


def _make_managed(order_id: str = "ORD-001", quantity: int = 100) -> ManagedOrder:
    req = OrderRequest(
        strategy_id="s1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=quantity,
        price=D("2450"),
        order_type=OrderType.MARKET,
    )
    return ManagedOrder(order_id=order_id, request=req)


class TestOverfillRejection:
    """M-05: Overfill must be rejected, not just logged."""

    @pytest.mark.asyncio
    async def test_overfill_is_rejected(self):
        """Fill qty exceeding remaining must return zero-qty stub."""
        ft = FillTracker()
        managed = _make_managed(quantity=100)

        # First fill: 95 of 100
        r1 = await ft.record_fill("ORD-001", 95, D("2450"), managed_order=managed)
        assert r1.fill_qty == 95

        # Second fill: 10 would make total 105 > 100 (OVERFILL)
        r2 = await ft.record_fill("ORD-001", 10, D("2451"), managed_order=managed)
        assert r2.fill_qty == 0  # Rejected — not recorded

        # Verify total fills stayed at 95
        fills = ft._fills.get("ORD-001", [])
        total = sum(f.fill_qty for f in fills)
        assert total == 95

    @pytest.mark.asyncio
    async def test_exact_fill_accepted(self):
        """Fill that exactly completes the order must be accepted."""
        ft = FillTracker()
        managed = _make_managed(quantity=100)

        r1 = await ft.record_fill("ORD-001", 90, D("2450"), managed_order=managed)
        assert r1.fill_qty == 90

        # Remaining is exactly 10
        r2 = await ft.record_fill("ORD-001", 10, D("2451"), managed_order=managed)
        assert r2.fill_qty == 10

        total = sum(f.fill_qty for f in ft._fills["ORD-001"])
        assert total == 100

    @pytest.mark.asyncio
    async def test_fill_without_managed_order_accepted(self):
        """Fill without managed_order reference skips overfill check."""
        ft = FillTracker()

        r = await ft.record_fill("ORD-002", 50, D("100"), managed_order=None)
        assert r.fill_qty == 50

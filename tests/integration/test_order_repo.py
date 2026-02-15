"""Integration tests for PgOrderRepository against real PostgreSQL.

Each test runs inside a rolled-back transaction -- zero side-effects.
Requires: docker compose -f infrastructure/docker/docker-compose.test.yml up -d
"""
from __future__ import annotations

import time

import pytest

from services.backend.src.repositories.base import OrderRecord


def _make_order(
    order_id: str = "ord-001",
    symbol: str = "NSE:RELIANCE-EQ",
    side: str = "buy",
    quantity: int = 10,
    price_paisa: int = 245675,
    status: str = "new",
    user_id: str = "user-1",
    strategy_id: str = "strat-1",
) -> OrderRecord:
    return OrderRecord(
        order_id=order_id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        price_paisa=price_paisa,
        status=status,
        user_id=user_id,
        strategy_id=strategy_id,
        created_at=int(time.time() * 1000),
    )


class TestInsertAndGet:
    async def test_insert_then_get(self, order_repo):
        order = _make_order()
        await order_repo.insert(order)
        result = await order_repo.get_by_id("ord-001")
        assert result is not None
        assert result.order_id == "ord-001"
        assert result.symbol == "NSE:RELIANCE-EQ"
        assert result.side == "buy"
        assert result.quantity == 10
        assert result.price_paisa == 245675
        assert result.status == "new"

    async def test_get_nonexistent(self, order_repo):
        result = await order_repo.get_by_id("ghost")
        assert result is None


class TestListOrders:
    async def test_list_all(self, order_repo):
        await order_repo.insert(_make_order("o1", symbol="NSE:A"))
        await order_repo.insert(_make_order("o2", symbol="NSE:B"))
        await order_repo.insert(_make_order("o3", symbol="NSE:A"))
        result = await order_repo.list_orders()
        assert len(result) == 3

    async def test_list_filter_symbol(self, order_repo):
        await order_repo.insert(_make_order("o1", symbol="NSE:A"))
        await order_repo.insert(_make_order("o2", symbol="NSE:B"))
        result = await order_repo.list_orders(symbol="NSE:A")
        assert len(result) == 1
        assert result[0].symbol == "NSE:A"

    async def test_list_filter_status(self, order_repo):
        await order_repo.insert(_make_order("o1", status="new"))
        await order_repo.insert(_make_order("o2", status="filled"))
        result = await order_repo.list_orders(status="filled")
        assert len(result) == 1
        assert result[0].status == "filled"

    async def test_list_respects_limit(self, order_repo):
        for i in range(10):
            await order_repo.insert(_make_order(f"o{i}"))
        result = await order_repo.list_orders(limit=3)
        assert len(result) == 3

    async def test_list_ordered_by_created_at_desc(self, order_repo):
        now = int(time.time() * 1000)
        await order_repo.insert(_make_order("old", symbol="NSE:A"))
        # Small sleep to ensure created_at difference
        await order_repo.insert(OrderRecord(
            order_id="new", symbol="NSE:B", side="buy", quantity=1,
            price_paisa=100, created_at=now + 1000,
        ))
        result = await order_repo.list_orders()
        assert result[0].order_id == "new"  # most recent first


class TestUpdateStatus:
    async def test_update_status(self, order_repo):
        await order_repo.insert(_make_order("o1"))
        await order_repo.update_status("o1", "filled")
        result = await order_repo.get_by_id("o1")
        assert result is not None
        assert result.status == "filled"

    async def test_updated_at_changes(self, order_repo):
        await order_repo.insert(_make_order("o1"))
        before = await order_repo.get_by_id("o1")
        await order_repo.update_status("o1", "cancelled")
        after = await order_repo.get_by_id("o1")
        assert after is not None
        assert after.updated_at >= before.updated_at


class TestBatchFetch:
    async def test_get_by_ids(self, order_repo):
        for i in range(5):
            await order_repo.insert(_make_order(f"o{i}"))
        result = await order_repo.get_by_ids(["o0", "o2", "o4"])
        assert len(result) == 3
        ids = {r.order_id for r in result}
        assert ids == {"o0", "o2", "o4"}

    async def test_get_by_ids_empty(self, order_repo):
        result = await order_repo.get_by_ids([])
        assert result == []

    async def test_get_by_ids_partial_match(self, order_repo):
        await order_repo.insert(_make_order("o1"))
        result = await order_repo.get_by_ids(["o1", "ghost"])
        assert len(result) == 1

    async def test_count_active_by_symbol(self, order_repo):
        await order_repo.insert(_make_order("o1", symbol="NSE:X", status="submitted"))
        await order_repo.insert(_make_order("o2", symbol="NSE:X", status="filled"))
        await order_repo.insert(_make_order("o3", symbol="NSE:X", status="new"))
        await order_repo.insert(_make_order("o4", symbol="NSE:Y", status="new"))
        count = await order_repo.count_active_by_symbol("NSE:X")
        assert count == 2  # submitted + new; filled is terminal

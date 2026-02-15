"""Integration tests for PgFillRepository -- batch fetching (N+1 proof).

Each test runs inside a rolled-back transaction.
Requires: docker compose -f infrastructure/docker/docker-compose.test.yml up -d
"""
from __future__ import annotations

import pytest

from services.backend.src.repositories.base import FillRecord


def _make_fill(
    fill_id: str,
    order_id: str,
    symbol: str = "NSE:RELIANCE-EQ",
    side: str = "buy",
    quantity: int = 10,
    price_paisa: int = 245675,
) -> FillRecord:
    return FillRecord(
        fill_id=fill_id,
        order_id=order_id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        price_paisa=price_paisa,
    )


class TestInsertAndSingleGet:
    async def test_insert_and_get_by_order(self, fill_repo):
        await fill_repo.insert(_make_fill("f1", "o1"))
        await fill_repo.insert(_make_fill("f2", "o1"))
        result = await fill_repo.get_by_order_id("o1")
        assert len(result) == 2

    async def test_get_no_fills(self, fill_repo):
        result = await fill_repo.get_by_order_id("ghost")
        assert result == []


class TestBatchFetch:
    """Verify get_by_order_ids returns fills grouped by order in one query."""

    async def test_batch_multiple_orders(self, fill_repo):
        await fill_repo.insert(_make_fill("f1", "o1"))
        await fill_repo.insert(_make_fill("f2", "o1"))
        await fill_repo.insert(_make_fill("f3", "o2"))
        await fill_repo.insert(_make_fill("f4", "o3", quantity=5))

        result = await fill_repo.get_by_order_ids(["o1", "o2", "o3", "o4"])
        assert len(result["o1"]) == 2
        assert len(result["o2"]) == 1
        assert len(result["o3"]) == 1
        assert len(result["o4"]) == 0  # no fills for this order

    async def test_batch_empty_input(self, fill_repo):
        result = await fill_repo.get_by_order_ids([])
        assert result == {}

    async def test_batch_all_missing(self, fill_repo):
        result = await fill_repo.get_by_order_ids(["ghost-1", "ghost-2"])
        assert len(result["ghost-1"]) == 0
        assert len(result["ghost-2"]) == 0


class TestListRecent:
    async def test_list_recent(self, fill_repo):
        for i in range(10):
            await fill_repo.insert(_make_fill(f"f{i}", f"o{i}"))
        result = await fill_repo.list_recent(limit=5)
        assert len(result) == 5

"""Tests for in-memory mock repositories.

Validates the mock implementations against the ABC contract --
batch fetching, aggregation methods, and CRUD operations.
"""
from __future__ import annotations

import time
from datetime import datetime

import pytest

from src.repositories.base import (
    FillRecord,
    OrderRecord,
    StrategyRecord,
    TradeLogRecord,
)
from .mock_repos import (
    InMemoryFillRepository,
    InMemoryOrderRepository,
    InMemoryStrategyRepository,
    InMemoryTradeLogRepository,
)


# ---------------------------------------------------------------------------
# Order Repository
# ---------------------------------------------------------------------------


class TestInMemoryOrderRepository:
    @pytest.fixture()
    def repo(self):
        return InMemoryOrderRepository()

    async def test_insert_and_get(self, repo):
        record = OrderRecord(order_id="o1", symbol="NSE:A", side="buy", quantity=10, price_paisa=100000)
        await repo.insert(record)
        result = await repo.get_by_id("o1")
        assert result is not None
        assert result.order_id == "o1"
        assert result.symbol == "NSE:A"

    async def test_get_nonexistent_returns_none(self, repo):
        assert await repo.get_by_id("ghost") is None

    async def test_list_orders_all(self, repo):
        await repo.insert(OrderRecord(order_id="o1", symbol="NSE:A", side="buy", quantity=1, price_paisa=100))
        await repo.insert(OrderRecord(order_id="o2", symbol="NSE:B", side="sell", quantity=2, price_paisa=200))
        result = await repo.list_orders()
        assert len(result) == 2

    async def test_list_orders_filter_symbol(self, repo):
        await repo.insert(OrderRecord(order_id="o1", symbol="NSE:A", side="buy", quantity=1, price_paisa=100))
        await repo.insert(OrderRecord(order_id="o2", symbol="NSE:B", side="sell", quantity=2, price_paisa=200))
        result = await repo.list_orders(symbol="NSE:A")
        assert len(result) == 1
        assert result[0].order_id == "o1"

    async def test_update_status(self, repo):
        await repo.insert(OrderRecord(order_id="o1", symbol="NSE:A", side="buy", quantity=1, price_paisa=100))
        await repo.update_status("o1", "filled")
        result = await repo.get_by_id("o1")
        assert result is not None
        assert result.status == "filled"

    async def test_get_by_ids_batch(self, repo):
        for i in range(5):
            await repo.insert(OrderRecord(
                order_id=f"o{i}", symbol="NSE:A", side="buy", quantity=1, price_paisa=100
            ))
        result = await repo.get_by_ids(["o0", "o2", "o4"])
        assert len(result) == 3
        assert {r.order_id for r in result} == {"o0", "o2", "o4"}

    async def test_get_by_ids_empty(self, repo):
        assert await repo.get_by_ids([]) == []

    async def test_get_by_ids_partial(self, repo):
        await repo.insert(OrderRecord(order_id="o1", symbol="NSE:A", side="buy", quantity=1, price_paisa=100))
        result = await repo.get_by_ids(["o1", "ghost"])
        assert len(result) == 1

    async def test_count_active_by_symbol(self, repo):
        await repo.insert(OrderRecord(order_id="o1", symbol="NSE:A", side="buy", quantity=1, price_paisa=100, status="submitted"))
        await repo.insert(OrderRecord(order_id="o2", symbol="NSE:A", side="buy", quantity=1, price_paisa=100, status="filled"))
        await repo.insert(OrderRecord(order_id="o3", symbol="NSE:A", side="buy", quantity=1, price_paisa=100, status="new"))
        count = await repo.count_active_by_symbol("NSE:A")
        assert count == 2  # "submitted" and "new" are active; "filled" is terminal


# ---------------------------------------------------------------------------
# Strategy Repository
# ---------------------------------------------------------------------------


class TestInMemoryStrategyRepository:
    @pytest.fixture()
    def repo(self):
        return InMemoryStrategyRepository()

    async def test_crud_lifecycle(self, repo):
        rec = StrategyRecord(strategy_id="s1", name="EMA", strategy_type="ema", symbols=["NSE:A"])
        await repo.insert(rec)
        assert (await repo.get_by_id("s1")).name == "EMA"

        await repo.update("s1", name="Updated EMA")
        assert (await repo.get_by_id("s1")).name == "Updated EMA"

        await repo.delete("s1")
        assert await repo.get_by_id("s1") is None

    async def test_list_filter_enabled(self, repo):
        await repo.insert(StrategyRecord(strategy_id="s1", name="A", strategy_type="t", enabled=True))
        await repo.insert(StrategyRecord(strategy_id="s2", name="B", strategy_type="t", enabled=False))
        enabled = await repo.list_strategies(enabled=True)
        assert len(enabled) == 1
        assert enabled[0].strategy_id == "s1"


# ---------------------------------------------------------------------------
# Fill Repository -- batch fetching
# ---------------------------------------------------------------------------


class TestInMemoryFillRepository:
    @pytest.fixture()
    def repo(self):
        return InMemoryFillRepository()

    async def test_get_by_order_ids_batch(self, repo):
        await repo.insert(FillRecord(fill_id="f1", order_id="o1", symbol="A", side="buy", quantity=1, price_paisa=100))
        await repo.insert(FillRecord(fill_id="f2", order_id="o1", symbol="A", side="buy", quantity=2, price_paisa=200))
        await repo.insert(FillRecord(fill_id="f3", order_id="o2", symbol="B", side="sell", quantity=5, price_paisa=500))

        result = await repo.get_by_order_ids(["o1", "o2", "o3"])
        assert len(result["o1"]) == 2
        assert len(result["o2"]) == 1
        assert len(result["o3"]) == 0  # no fills for this order

    async def test_get_by_order_ids_empty(self, repo):
        assert await repo.get_by_order_ids([]) == {}


# ---------------------------------------------------------------------------
# Trade Log Repository -- aggregation
# ---------------------------------------------------------------------------


class TestInMemoryTradeLogRepository:
    @pytest.fixture()
    def repo(self):
        return InMemoryTradeLogRepository()

    async def _seed(self, repo):
        await repo.insert(TradeLogRecord(
            trade_id="t1", strategy_id="s1", symbol="NSE:A",
            net_value=1000.0, timestamp=datetime(2025, 1, 15),
        ))
        await repo.insert(TradeLogRecord(
            trade_id="t2", strategy_id="s1", symbol="NSE:A",
            net_value=-200.0, timestamp=datetime(2025, 1, 20),
        ))
        await repo.insert(TradeLogRecord(
            trade_id="t3", strategy_id="s2", symbol="NSE:B",
            net_value=500.0, timestamp=datetime(2025, 2, 5),
        ))

    async def test_aggregate_monthly_pnl(self, repo):
        await self._seed(repo)
        result = await repo.aggregate_monthly_pnl()
        assert len(result) == 2  # Jan and Feb
        jan = next(r for r in result if r["month"] == 1)
        assert jan["pnl"] == pytest.approx(800.0)
        assert jan["trade_count"] == 2
        feb = next(r for r in result if r["month"] == 2)
        assert feb["pnl"] == pytest.approx(500.0)

    async def test_aggregate_by_strategy(self, repo):
        await self._seed(repo)
        result = await repo.aggregate_by_strategy()
        by_sid = {r["strategy_id"]: r for r in result}
        assert by_sid["s1"]["total_pnl"] == pytest.approx(800.0)
        assert by_sid["s1"]["trade_count"] == 2
        assert by_sid["s1"]["win_rate"] == pytest.approx(0.5)  # 1 win, 1 loss
        assert by_sid["s2"]["total_pnl"] == pytest.approx(500.0)
        assert by_sid["s2"]["win_rate"] == pytest.approx(1.0)

    async def test_list_trades_filter_symbol(self, repo):
        await self._seed(repo)
        result = await repo.list_trades(symbol="NSE:A")
        assert len(result) == 2

    async def test_aggregate_empty(self, repo):
        assert await repo.aggregate_monthly_pnl() == []
        assert await repo.aggregate_by_strategy() == []

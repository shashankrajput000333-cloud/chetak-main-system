"""Integration tests for PgTradeLogRepository -- aggregation queries.

Verifies monthly P&L and per-strategy aggregation with real PostgreSQL
GROUP BY, SUM, and CASE expressions.

Each test runs inside a rolled-back transaction.
Requires: docker compose -f infrastructure/docker/docker-compose.test.yml up -d
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from services.backend.src.repositories.base import TradeLogRecord


async def _seed_trades(repo) -> None:
    """Insert a representative set of trades spanning two months and two strategies."""
    trades = [
        # January -- strategy s1
        TradeLogRecord(
            trade_id="t1", order_id="o1", strategy_id="s1", symbol="NSE:RELIANCE-EQ",
            side="buy", quantity=10, fill_price=2456.75, net_value=1000.0,
            timestamp=datetime(2025, 1, 10, tzinfo=timezone.utc),
        ),
        TradeLogRecord(
            trade_id="t2", order_id="o2", strategy_id="s1", symbol="NSE:RELIANCE-EQ",
            side="sell", quantity=10, fill_price=2450.0, net_value=-200.0,
            timestamp=datetime(2025, 1, 20, tzinfo=timezone.utc),
        ),
        # January -- strategy s2
        TradeLogRecord(
            trade_id="t3", order_id="o3", strategy_id="s2", symbol="NSE:INFY-EQ",
            side="buy", quantity=5, fill_price=1500.0, net_value=500.0,
            timestamp=datetime(2025, 1, 25, tzinfo=timezone.utc),
        ),
        # February -- strategy s1
        TradeLogRecord(
            trade_id="t4", order_id="o4", strategy_id="s1", symbol="NSE:TCS-EQ",
            side="buy", quantity=8, fill_price=3800.0, net_value=2000.0,
            timestamp=datetime(2025, 2, 5, tzinfo=timezone.utc),
        ),
        # February -- strategy s2 (loss)
        TradeLogRecord(
            trade_id="t5", order_id="o5", strategy_id="s2", symbol="NSE:INFY-EQ",
            side="sell", quantity=5, fill_price=1480.0, net_value=-100.0,
            timestamp=datetime(2025, 2, 15, tzinfo=timezone.utc),
        ),
    ]
    for t in trades:
        await repo.insert(t)


class TestAggregateMonthlyPnl:
    async def test_monthly_grouping(self, trade_log_repo):
        await _seed_trades(trade_log_repo)
        result = await trade_log_repo.aggregate_monthly_pnl()
        by_month = {(r["year"], r["month"]): r for r in result}

        jan = by_month[(2025, 1)]
        assert jan["trade_count"] == 3
        assert jan["pnl"] == pytest.approx(1300.0)  # 1000 - 200 + 500

        feb = by_month[(2025, 2)]
        assert feb["trade_count"] == 2
        assert feb["pnl"] == pytest.approx(1900.0)  # 2000 - 100

    async def test_empty_table(self, trade_log_repo):
        result = await trade_log_repo.aggregate_monthly_pnl()
        assert result == []


class TestAggregateByStrategy:
    async def test_strategy_grouping(self, trade_log_repo):
        await _seed_trades(trade_log_repo)
        result = await trade_log_repo.aggregate_by_strategy()
        by_sid = {r["strategy_id"]: r for r in result}

        s1 = by_sid["s1"]
        assert s1["trade_count"] == 3
        assert s1["total_pnl"] == pytest.approx(2800.0)  # 1000 - 200 + 2000
        # Win rate: 2 wins out of 3 = 0.6667
        assert s1["win_rate"] == pytest.approx(0.6667, abs=0.01)

        s2 = by_sid["s2"]
        assert s2["trade_count"] == 2
        assert s2["total_pnl"] == pytest.approx(400.0)  # 500 - 100
        assert s2["win_rate"] == pytest.approx(0.5)

    async def test_empty_table(self, trade_log_repo):
        result = await trade_log_repo.aggregate_by_strategy()
        assert result == []


class TestListTrades:
    async def test_filter_by_symbol(self, trade_log_repo):
        await _seed_trades(trade_log_repo)
        result = await trade_log_repo.list_trades(symbol="NSE:INFY-EQ")
        assert len(result) == 2
        assert all(r.symbol == "NSE:INFY-EQ" for r in result)

    async def test_filter_by_strategy(self, trade_log_repo):
        await _seed_trades(trade_log_repo)
        result = await trade_log_repo.list_trades(strategy_id="s1")
        assert len(result) == 3

    async def test_limit(self, trade_log_repo):
        await _seed_trades(trade_log_repo)
        result = await trade_log_repo.list_trades(limit=2)
        assert len(result) == 2

"""Integration tests for PgStrategyRepository against real PostgreSQL.

Each test runs inside a rolled-back transaction.
Requires: docker compose -f infrastructure/docker/docker-compose.test.yml up -d
"""
from __future__ import annotations

import pytest

from services.backend.src.repositories.base import StrategyRecord


def _make_strategy(
    strategy_id: str = "strat-1",
    name: str = "EMA Crossover",
    strategy_type: str = "ema_crossover",
    symbols: list[str] | None = None,
    enabled: bool = True,
    risk_budget: float = 50000.0,
    max_position_size: int = 100,
) -> StrategyRecord:
    return StrategyRecord(
        strategy_id=strategy_id,
        name=name,
        strategy_type=strategy_type,
        symbols=symbols or ["NSE:RELIANCE-EQ"],
        enabled=enabled,
        risk_budget=risk_budget,
        max_position_size=max_position_size,
    )


class TestInsertAndGet:
    async def test_insert_and_get(self, strategy_repo):
        rec = _make_strategy()
        await strategy_repo.insert(rec)
        result = await strategy_repo.get_by_id("strat-1")
        assert result is not None
        assert result.name == "EMA Crossover"
        assert result.strategy_type == "ema_crossover"
        assert result.symbols == ["NSE:RELIANCE-EQ"]
        assert result.enabled is True
        assert result.risk_budget == 50000.0

    async def test_get_nonexistent(self, strategy_repo):
        assert await strategy_repo.get_by_id("ghost") is None


class TestListStrategies:
    async def test_list_all(self, strategy_repo):
        await strategy_repo.insert(_make_strategy("s1", name="A"))
        await strategy_repo.insert(_make_strategy("s2", name="B"))
        result = await strategy_repo.list_strategies()
        assert len(result) == 2

    async def test_list_filter_enabled(self, strategy_repo):
        await strategy_repo.insert(_make_strategy("s1", enabled=True))
        await strategy_repo.insert(_make_strategy("s2", enabled=False))
        enabled = await strategy_repo.list_strategies(enabled=True)
        disabled = await strategy_repo.list_strategies(enabled=False)
        assert len(enabled) == 1
        assert enabled[0].strategy_id == "s1"
        assert len(disabled) == 1
        assert disabled[0].strategy_id == "s2"


class TestUpdate:
    async def test_update_name(self, strategy_repo):
        await strategy_repo.insert(_make_strategy("s1", name="Old"))
        await strategy_repo.update("s1", name="New")
        result = await strategy_repo.get_by_id("s1")
        assert result is not None
        assert result.name == "New"

    async def test_update_enabled_flag(self, strategy_repo):
        await strategy_repo.insert(_make_strategy("s1", enabled=True))
        await strategy_repo.update("s1", enabled=False)
        result = await strategy_repo.get_by_id("s1")
        assert result is not None
        assert result.enabled is False

    async def test_update_risk_budget(self, strategy_repo):
        await strategy_repo.insert(_make_strategy("s1", risk_budget=50000.0))
        await strategy_repo.update("s1", risk_budget=75000.0)
        result = await strategy_repo.get_by_id("s1")
        assert result is not None
        assert result.risk_budget == 75000.0


class TestDelete:
    async def test_delete(self, strategy_repo):
        await strategy_repo.insert(_make_strategy("s1"))
        await strategy_repo.delete("s1")
        assert await strategy_repo.get_by_id("s1") is None

    async def test_delete_nonexistent_is_noop(self, strategy_repo):
        # Should not raise
        await strategy_repo.delete("ghost")

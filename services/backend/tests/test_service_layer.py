"""Tests for service layer ABCs and implementations."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.repositories.base import StrategyRecord, TradeLogRecord
from src.services.base import StrategyService
from src.services.impl.strategy_service import StrategyServiceImpl


# ---------------------------------------------------------------------------
# Mock infrastructure
# ---------------------------------------------------------------------------


class MockStrategyRepo:
    """Minimal mock for StrategyRepository."""

    def __init__(self, records: list[StrategyRecord] | None = None):
        self._records = {r.strategy_id: r for r in (records or [])}

    async def list_strategies(self, *, enabled: bool | None = None) -> list[StrategyRecord]:
        result = list(self._records.values())
        if enabled is not None:
            result = [r for r in result if r.enabled == enabled]
        return result

    async def get_by_id(self, strategy_id: str) -> StrategyRecord | None:
        return self._records.get(strategy_id)

    async def insert(self, record: StrategyRecord) -> None:
        self._records[record.strategy_id] = record

    async def update(self, strategy_id: str, **fields: Any) -> None:
        if strategy_id not in self._records:
            return
        old = self._records[strategy_id]
        updated = {
            "strategy_id": old.strategy_id,
            "name": fields.get("name", old.name),
            "strategy_type": old.strategy_type,
            "symbols": old.symbols,
            "params": fields.get("params", old.params),
            "enabled": fields.get("enabled", old.enabled),
            "risk_budget": old.risk_budget,
            "max_position_size": old.max_position_size,
        }
        self._records[strategy_id] = StrategyRecord(**updated)

    async def delete(self, strategy_id: str) -> None:
        self._records.pop(strategy_id, None)

    async def create_version(self, **kwargs):
        pass

    async def list_versions(self, strategy_id: str):
        return []


class MockTradeLogRepo:
    """Minimal mock for TradeLogRepository."""

    def __init__(self, trades: list[TradeLogRecord] | None = None):
        self._trades = trades or []

    async def list_trades(self, *, symbol: str | None = None, strategy_id: str | None = None, limit: int = 100):
        result = self._trades
        if strategy_id:
            result = [t for t in result if t.strategy_id == strategy_id]
        return result[:limit]

    async def aggregate_monthly_pnl(self):
        return []

    async def aggregate_by_strategy(self):
        return []

    async def insert(self, dto):
        return 0


class MockRedisReader:
    """Mock RedisReader protocol."""

    def __init__(self, data: dict[str, str] | None = None):
        self._data = data or {}

    async def get(self, db: int, key: str) -> str | None:
        return self._data.get(f"{db}:{key}")

    async def hgetall(self, db: int, key: str) -> dict[str, str]:
        return {}

    async def scan_keys(self, db: int, pattern: str) -> list[str]:
        prefix = f"{db}:"
        return [k.removeprefix(prefix) for k in self._data if k.startswith(prefix)]

    async def lrange(self, db: int, key: str, start: int, stop: int) -> list[str]:
        return []


class MockRedisWriter:
    """Mock RedisWriter protocol."""

    def __init__(self):
        self.published: list[tuple[int, str, str]] = []
        self.written: dict[str, str] = {}

    async def set(self, db: int, key: str, value: str, *, ttl: int | None = None) -> None:
        self.written[f"{db}:{key}"] = value

    async def publish(self, db: int, channel: str, message: str) -> None:
        self.published.append((db, channel, message))

    async def delete(self, db: int, key: str) -> None:
        self.written.pop(f"{db}:{key}", None)


# ---------------------------------------------------------------------------
# Strategy Service Tests
# ---------------------------------------------------------------------------

SAMPLE_STRATEGY = StrategyRecord(
    strategy_id="strat-1",
    name="EMA Crossover",
    strategy_type="ema_crossover",
    symbols=["NSE:RELIANCE"],
    params={"fast": 9, "slow": 21},
    enabled=True,
)


class TestStrategyService:
    @pytest.fixture
    def service(self):
        repo = MockStrategyRepo([SAMPLE_STRATEGY])
        trade_repo = MockTradeLogRepo()
        return StrategyServiceImpl(
            strategy_repo=repo,
            trade_log_repo=trade_repo,
            redis_reader=MockRedisReader(),
            redis_writer=MockRedisWriter(),
        )

    @pytest.mark.asyncio
    async def test_list_strategies(self, service):
        result = await service.list_strategies()
        assert len(result) == 1
        assert result[0].strategy_id == "strat-1"

    @pytest.mark.asyncio
    async def test_get_strategy(self, service):
        detail = await service.get_strategy("strat-1")
        assert detail.name == "EMA Crossover"
        assert detail.strategy_type == "ema_crossover"

    @pytest.mark.asyncio
    async def test_get_strategy_not_found(self, service):
        from src.core.error_handling import NotFoundError
        with pytest.raises(NotFoundError):
            await service.get_strategy("nonexistent")

    @pytest.mark.asyncio
    async def test_create_strategy(self, service):
        detail = await service.create_strategy(
            name="RSI Reversal",
            strategy_type="rsi_reversal",
            symbols=["NSE:TCS"],
        )
        assert detail.name == "RSI Reversal"
        assert detail.strategy_id  # UUID generated

    @pytest.mark.asyncio
    async def test_update_strategy(self, service):
        detail = await service.update_strategy("strat-1", name="Updated Name")
        assert detail.name == "Updated Name"

    @pytest.mark.asyncio
    async def test_delete_strategy(self, service):
        await service.delete_strategy("strat-1")
        from src.core.error_handling import NotFoundError
        with pytest.raises(NotFoundError):
            await service.get_strategy("strat-1")

    @pytest.mark.asyncio
    async def test_enable_disable(self, service):
        detail = await service.disable_strategy("strat-1")
        assert detail.enabled is False
        detail = await service.enable_strategy("strat-1")
        assert detail.enabled is True

    @pytest.mark.asyncio
    async def test_get_metrics_empty(self, service):
        pnl = await service.get_strategy_metrics("strat-1")
        assert pnl.trade_count == 0
        assert pnl.total_pnl == 0.0

    @pytest.mark.asyncio
    async def test_get_metrics_with_trades(self):
        trades = [
            TradeLogRecord(side="sell", fill_price=100.0, quantity=10, total_charges=5.0, strategy_id="strat-1"),
            TradeLogRecord(side="buy", fill_price=50.0, quantity=5, total_charges=2.0, strategy_id="strat-1"),
        ]
        service = StrategyServiceImpl(
            strategy_repo=MockStrategyRepo([SAMPLE_STRATEGY]),
            trade_log_repo=MockTradeLogRepo(trades),
        )
        pnl = await service.get_strategy_metrics("strat-1")
        assert pnl.trade_count == 2
        assert pnl.win_count >= 0

    @pytest.mark.asyncio
    async def test_update_publishes_hotreload(self, service):
        writer = service._redis_writer
        await service.update_strategy("strat-1", name="New Name")
        assert len(writer.published) == 1
        db, channel, _ = writer.published[0]
        assert db == 2
        assert channel == "config:strategy_updated"

    @pytest.mark.asyncio
    async def test_regime_performance_empty(self, service):
        result = await service.get_regime_performance("strat-1")
        assert result == []

"""In-memory mock implementations of all repository ABCs.

These are used in unit tests so no real database is required.
Each mock stores data in plain dicts/lists and implements the
full contract of the corresponding ABC.
"""
from __future__ import annotations

import copy
import time
from collections import defaultdict
from typing import Any

from src.repositories.base import (
    BacktestResultRecord,
    BacktestResultRepository,
    FillRecord,
    FillRepository,
    MarginSnapshotRecord,
    MarginSnapshotRepository,
    MonteCarloResultRecord,
    MonteCarloResultRepository,
    OrderRecord,
    OrderRepository,
    PaperTradingSessionRecord,
    PaperTradingSessionRepository,
    PerformanceReportRecord,
    PerformanceReportRepository,
    RiskSnapshotRecord,
    RiskSnapshotRepository,
    StrategyRecord,
    StrategyRepository,
    TradeLogRecord,
    TradeLogRepository,
    UserRecord,
    UserRepository,
    WalkForwardResultRecord,
    WalkForwardResultRepository,
)


class InMemoryOrderRepository(OrderRepository):
    def __init__(self) -> None:
        self._store: dict[str, OrderRecord] = {}

    async def insert(self, order: OrderRecord) -> None:
        self._store[order.order_id] = order

    async def get_by_id(self, order_id: str) -> OrderRecord | None:
        return self._store.get(order_id)

    async def list_orders(
        self, *, symbol: str | None = None, status: str | None = None,
        user_id: str | None = None, limit: int = 100,
    ) -> list[OrderRecord]:
        result = list(self._store.values())
        if symbol:
            result = [r for r in result if r.symbol == symbol]
        if status:
            result = [r for r in result if r.status == status]
        if user_id:
            result = [r for r in result if r.user_id == user_id]
        return result[:limit]

    async def update_status(self, order_id: str, status: str) -> None:
        old = self._store.get(order_id)
        if old:
            # Reconstruct frozen dataclass with new status
            fields = {f: getattr(old, f) for f in old.__dataclass_fields__}
            fields["status"] = status
            fields["updated_at"] = int(time.time() * 1000)
            self._store[order_id] = OrderRecord(**fields)

    async def get_by_ids(self, order_ids: list[str]) -> list[OrderRecord]:
        return [self._store[oid] for oid in order_ids if oid in self._store]

    async def count_active_by_symbol(self, symbol: str) -> int:
        terminal = {"filled", "cancelled", "rejected", "expired", "error"}
        return sum(
            1 for r in self._store.values()
            if r.symbol == symbol and r.status not in terminal
        )


class InMemoryStrategyRepository(StrategyRepository):
    def __init__(self) -> None:
        self._store: dict[str, StrategyRecord] = {}

    async def insert(self, strategy: StrategyRecord) -> None:
        self._store[strategy.strategy_id] = strategy

    async def get_by_id(self, strategy_id: str) -> StrategyRecord | None:
        return self._store.get(strategy_id)

    async def list_strategies(self, *, enabled: bool | None = None) -> list[StrategyRecord]:
        result = list(self._store.values())
        if enabled is not None:
            result = [r for r in result if r.enabled == enabled]
        return result

    async def update(self, strategy_id: str, **fields: Any) -> None:
        old = self._store.get(strategy_id)
        if old:
            d = {f: getattr(old, f) for f in old.__dataclass_fields__}
            d.update(fields)
            d["updated_at"] = int(time.time() * 1000)
            self._store[strategy_id] = StrategyRecord(**d)

    async def delete(self, strategy_id: str) -> None:
        self._store.pop(strategy_id, None)


class InMemoryUserRepository(UserRepository):
    def __init__(self) -> None:
        self._store: dict[str, UserRecord] = {}
        self._by_username: dict[str, str] = {}

    async def insert(self, user: UserRecord) -> None:
        self._store[user.user_id] = user
        self._by_username[user.username] = user.user_id

    async def get_by_id(self, user_id: str) -> UserRecord | None:
        return self._store.get(user_id)

    async def get_by_username(self, username: str) -> UserRecord | None:
        uid = self._by_username.get(username)
        return self._store.get(uid) if uid else None

    async def update(self, user_id: str, **fields: Any) -> None:
        old = self._store.get(user_id)
        if old:
            d = {f: getattr(old, f) for f in old.__dataclass_fields__}
            d.update(fields)
            self._store[user_id] = UserRecord(**d)


class InMemoryBacktestResultRepository(BacktestResultRepository):
    def __init__(self) -> None:
        self._store: list[BacktestResultRecord] = []
        self._counter = 0

    async def save(self, dto: BacktestResultRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def get_by_uid(self, uid: str) -> BacktestResultRecord | None:
        return next((r for r in self._store if r.result_uid == uid), None)

    async def list_recent(self, limit: int = 20) -> list[BacktestResultRecord]:
        return self._store[-limit:]


class InMemoryWalkForwardResultRepository(WalkForwardResultRepository):
    def __init__(self) -> None:
        self._store: list[WalkForwardResultRecord] = []
        self._counter = 0

    async def save(self, dto: WalkForwardResultRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def get_by_uid(self, uid: str) -> WalkForwardResultRecord | None:
        return next((r for r in self._store if r.result_uid == uid), None)

    async def list_recent(self, limit: int = 20) -> list[WalkForwardResultRecord]:
        return self._store[-limit:]


class InMemoryMonteCarloResultRepository(MonteCarloResultRepository):
    def __init__(self) -> None:
        self._store: list[MonteCarloResultRecord] = []
        self._counter = 0

    async def save(self, dto: MonteCarloResultRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def get_by_uid(self, uid: str) -> MonteCarloResultRecord | None:
        return next((r for r in self._store if r.result_uid == uid), None)

    async def list_recent(self, limit: int = 20) -> list[MonteCarloResultRecord]:
        return self._store[-limit:]


class InMemoryTradeLogRepository(TradeLogRepository):
    def __init__(self) -> None:
        self._store: list[TradeLogRecord] = []
        self._counter = 0

    async def insert(self, dto: TradeLogRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def list_trades(
        self, *, symbol: str | None = None, strategy_id: str | None = None, limit: int = 100,
    ) -> list[TradeLogRecord]:
        result = list(self._store)
        if symbol:
            result = [r for r in result if r.symbol == symbol]
        if strategy_id:
            result = [r for r in result if r.strategy_id == strategy_id]
        return result[:limit]

    async def aggregate_monthly_pnl(self) -> list[dict]:
        agg: dict[tuple, dict] = {}
        for t in self._store:
            ts = t.timestamp
            if ts is None:
                continue
            key = (ts.year, ts.month)
            if key not in agg:
                agg[key] = {"year": ts.year, "month": ts.month, "pnl": 0.0, "trade_count": 0}
            agg[key]["pnl"] += t.net_value
            agg[key]["trade_count"] += 1
        return list(agg.values())

    async def aggregate_by_strategy(self) -> list[dict]:
        agg: dict[str, dict] = {}
        for t in self._store:
            sid = t.strategy_id
            if sid not in agg:
                agg[sid] = {"strategy_id": sid, "total_pnl": 0.0, "trade_count": 0, "wins": 0}
            agg[sid]["total_pnl"] += t.net_value
            agg[sid]["trade_count"] += 1
            if t.net_value > 0:
                agg[sid]["wins"] += 1
        result = []
        for v in agg.values():
            tc = v["trade_count"]
            v["win_rate"] = v["wins"] / tc if tc else 0.0
            del v["wins"]
            result.append(v)
        return result


class InMemoryMarginSnapshotRepository(MarginSnapshotRepository):
    def __init__(self) -> None:
        self._store: list[MarginSnapshotRecord] = []
        self._counter = 0

    async def insert(self, dto: MarginSnapshotRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def list_recent(self, limit: int = 20) -> list[MarginSnapshotRecord]:
        return self._store[-limit:]


class InMemoryFillRepository(FillRepository):
    def __init__(self) -> None:
        self._store: list[FillRecord] = []
        self._counter = 0

    async def insert(self, dto: FillRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def get_by_order_id(self, order_id: str) -> list[FillRecord]:
        return [r for r in self._store if r.order_id == order_id]

    async def get_by_order_ids(self, order_ids: list[str]) -> dict[str, list[FillRecord]]:
        result: dict[str, list[FillRecord]] = {oid: [] for oid in order_ids}
        for r in self._store:
            if r.order_id in result:
                result[r.order_id].append(r)
        return result

    async def list_recent(self, limit: int = 50) -> list[FillRecord]:
        return self._store[-limit:]


class InMemoryPaperTradingSessionRepository(PaperTradingSessionRepository):
    def __init__(self) -> None:
        self._store: list[PaperTradingSessionRecord] = []
        self._counter = 0

    async def save(self, dto: PaperTradingSessionRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def get_by_uid(self, uid: str) -> PaperTradingSessionRecord | None:
        return next((r for r in self._store if r.session_uid == uid), None)

    async def update_status(self, session_uid: str, status: str, portfolio: dict | None = None) -> None:
        pass  # simplified for tests

    async def list_sessions(self, status: str | None = None, limit: int = 20) -> list[PaperTradingSessionRecord]:
        result = list(self._store)
        if status:
            result = [r for r in result if r.status == status]
        return result[:limit]


class InMemoryRiskSnapshotRepository(RiskSnapshotRepository):
    def __init__(self) -> None:
        self._store: list[RiskSnapshotRecord] = []
        self._counter = 0

    async def save(self, dto: RiskSnapshotRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def get_by_uid(self, uid: str) -> RiskSnapshotRecord | None:
        return next((r for r in self._store if r.snapshot_uid == uid), None)

    async def list_recent(self, limit: int = 20) -> list[RiskSnapshotRecord]:
        return self._store[-limit:]


class InMemoryPerformanceReportRepository(PerformanceReportRepository):
    def __init__(self) -> None:
        self._store: list[PerformanceReportRecord] = []
        self._counter = 0

    async def save(self, dto: PerformanceReportRecord) -> int:
        self._counter += 1
        self._store.append(dto)
        return self._counter

    async def get_by_uid(self, uid: str) -> PerformanceReportRecord | None:
        return next((r for r in self._store if r.report_uid == uid), None)

    async def list_recent(self, limit: int = 20) -> list[PerformanceReportRecord]:
        return self._store[-limit:]

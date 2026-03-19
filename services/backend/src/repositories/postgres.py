"""PostgreSQL (asyncpg) implementations of repository interfaces.

These are the Adapter-layer concrete classes that the application wires at
startup.  Logic-layer code never imports from this module directly -- it
depends on the ABCs in ``base.py``.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import asyncpg

from .base import (
    BacktestResultRecord,
    BacktestResultRepository,
    BulkRepository,
    FillRecord,
    FillRepository,
    FundamentalDataRecord,
    FundamentalDataRepository,
    InstrumentRecord,
    InstrumentRepository,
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
from .mapper import json_col

logger = logging.getLogger(__name__)

__all__ = [
    "PgOrderRepository", "PgStrategyRepository", "PgUserRepository",
    "PgBacktestResultRepository", "PgWalkForwardResultRepository",
    "PgPaperTradingSessionRepository", "PgMonteCarloResultRepository",
    "PgRiskSnapshotRepository", "PgPerformanceReportRepository",
    "PgTradeLogRepository", "PgMarginSnapshotRepository", "PgFillRepository",
    "PgInstrumentRepository", "PgFundamentalDataRepository",
    "PgBulkRepository",
]


class PgOrderRepository(OrderRepository):
    """asyncpg-backed order repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, order: OrderRecord) -> None:
        await self._pool.execute(
            """
            INSERT INTO orders
                (order_id, symbol, side, quantity, price_paisa, order_type,
                 status, user_id, strategy_id, broker_order_id, created_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
            """,
            order.order_id,
            order.symbol,
            order.side,
            order.quantity,
            order.price_paisa,
            order.order_type,
            order.status,
            order.user_id,
            order.strategy_id,
            order.broker_order_id,
            order.created_at or int(time.time() * 1000),
        )

    async def get_by_id(self, order_id: str) -> OrderRecord | None:
        row = await self._pool.fetchrow(
            "SELECT * FROM orders WHERE order_id = $1", order_id
        )
        return self._to_record(row) if row else None

    # Allowlist of filterable columns -- guards against SQL injection in
    # dynamic WHERE clause construction.
    _ORDER_FILTER_COLS = frozenset({"symbol", "status", "user_id"})

    async def list_orders(
        self,
        *,
        symbol: str | None = None,
        status: str | None = None,
        user_id: str | None = None,
        limit: int = 100,
    ) -> list[OrderRecord]:
        clauses: list[str] = []
        args: list[Any] = []
        idx = 1

        for col, val in [("symbol", symbol), ("status", status), ("user_id", user_id)]:
            if val is not None and col in self._ORDER_FILTER_COLS:
                clauses.append(f"{col} = ${idx}")
                args.append(val)
                idx += 1

        where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        query = f"SELECT * FROM orders{where_sql} ORDER BY created_at DESC LIMIT ${idx}"
        args.append(limit)

        rows = await self._pool.fetch(query, *args)
        return [self._to_record(r) for r in rows]

    async def update_status(self, order_id: str, status: str) -> None:
        await self._pool.execute(
            "UPDATE orders SET status = $1, updated_at = $2 WHERE order_id = $3",
            status,
            int(time.time() * 1000),
            order_id,
        )

    async def get_by_ids(self, order_ids: list[str]) -> list[OrderRecord]:
        """Batch-fetch orders -- single round-trip for N order IDs."""
        if not order_ids:
            return []
        rows = await self._pool.fetch(
            "SELECT * FROM orders WHERE order_id = ANY($1::text[]) ORDER BY created_at DESC",
            order_ids,
        )
        return [self._to_record(r) for r in rows]

    async def count_active_by_symbol(self, symbol: str) -> int:
        """Count active orders for risk pre-trade check (uses partial index)."""
        row = await self._pool.fetchrow(
            """SELECT COUNT(*) AS cnt FROM orders
               WHERE symbol = $1
                 AND status NOT IN ('filled','cancelled','rejected','expired','error')""",
            symbol,
        )
        return int(row["cnt"]) if row else 0

    @staticmethod
    def _to_record(row: asyncpg.Record) -> OrderRecord:
        return OrderRecord(
            order_id=row["order_id"],
            symbol=row["symbol"],
            side=row["side"],
            quantity=row["quantity"],
            price_paisa=row["price_paisa"],
            order_type=row.get("order_type", "MARKET"),
            status=row.get("status", "new"),
            user_id=row.get("user_id", ""),
            strategy_id=row.get("strategy_id", ""),
            broker_order_id=row.get("broker_order_id", ""),
            created_at=row.get("created_at", 0),
            updated_at=row.get("updated_at", 0),
        )


class PgStrategyRepository(StrategyRepository):
    """asyncpg-backed strategy repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, strategy: StrategyRecord) -> None:
        # Merge well-known fields back into the JSONB blob for storage.
        parameters = {
            **strategy.params,
            "symbols": strategy.symbols,
            "risk_budget": strategy.risk_budget,
            "max_position_size": strategy.max_position_size,
        }
        # created_at is TIMESTAMPTZ DEFAULT NOW() — let DB handle it.
        await self._pool.execute(
            """
            INSERT INTO strategies
                (strategy_id, name, strategy_type, parameters, is_active)
            VALUES ($1,$2,$3,$4,$5)
            """,
            strategy.strategy_id,
            strategy.name,
            strategy.strategy_type,
            json.dumps(parameters),
            strategy.enabled,
        )

    async def get_by_id(self, strategy_id: str) -> StrategyRecord | None:
        row = await self._pool.fetchrow(
            "SELECT * FROM strategies WHERE strategy_id = $1", strategy_id
        )
        return self._to_record(row) if row else None

    async def list_strategies(self, *, enabled: bool | None = None) -> list[StrategyRecord]:
        if enabled is not None:
            rows = await self._pool.fetch(
                "SELECT * FROM strategies WHERE is_active = $1 ORDER BY created_at DESC",
                enabled,
            )
        else:
            rows = await self._pool.fetch(
                "SELECT * FROM strategies ORDER BY created_at DESC"
            )
        return [self._to_record(r) for r in rows]

    # Allowlist of DTO fields that callers may pass to update().
    _STRATEGY_UPDATABLE = frozenset({
        "name", "strategy_type", "symbols", "params",
        "enabled", "risk_budget", "max_position_size",
    })

    # Fields stored inside the `parameters` JSONB blob.
    _JSONB_FIELDS = frozenset({"symbols", "params", "risk_budget", "max_position_size"})

    async def update(self, strategy_id: str, **fields: Any) -> None:
        if not fields:
            return
        for key in fields:
            if key not in self._STRATEGY_UPDATABLE:
                raise ValueError(f"Field '{key}' is not updatable on strategies")

        sets: list[str] = []
        args: list[Any] = []
        idx = 1

        # Map `enabled` -> `is_active` (actual DB column)
        if "enabled" in fields:
            sets.append(f"is_active = ${idx}")
            args.append(fields.pop("enabled"))
            idx += 1

        # Map `name` / `strategy_type` directly (real DB columns)
        for col in ("name", "strategy_type"):
            if col in fields:
                sets.append(f"{col} = ${idx}")
                args.append(fields.pop(col))
                idx += 1

        # Remaining fields live inside the `parameters` JSONB column.
        # Merge into existing blob to avoid overwriting unrelated keys.
        jsonb_updates = {k: v for k, v in fields.items() if k in self._JSONB_FIELDS}
        if jsonb_updates:
            # Fetch current parameters to merge
            row = await self._pool.fetchrow(
                "SELECT parameters FROM strategies WHERE strategy_id = $1",
                strategy_id,
            )
            current = json_col(row, "parameters", default={}) if row else {}

            # `params` is the generic dict — merge its keys, not nest it
            if "params" in jsonb_updates:
                current.update(jsonb_updates.pop("params"))
            # Remaining well-known keys (symbols, risk_budget, max_position_size)
            current.update(jsonb_updates)

            sets.append(f"parameters = ${idx}")
            args.append(json.dumps(current))
            idx += 1

        if not sets:
            return

        sets.append("updated_at = NOW()")
        args.append(strategy_id)
        query = f"UPDATE strategies SET {', '.join(sets)} WHERE strategy_id = ${idx}"
        await self._pool.execute(query, *args)

    async def delete(self, strategy_id: str) -> None:
        await self._pool.execute(
            "DELETE FROM strategies WHERE strategy_id = $1", strategy_id
        )

    async def create_version(
        self,
        strategy_id: str,
        parameters: dict[str, Any],
        change_reason: str = "",
        user_id: int | None = None,
    ) -> int:
        """Create a new version snapshot for a strategy. Returns the version number."""
        row = await self._pool.fetchrow(
            "SELECT COALESCE(MAX(version), 0) AS max_v FROM strategy_versions WHERE strategy_id = $1",
            strategy_id,
        )
        next_version = (row["max_v"] if row else 0) + 1
        await self._pool.execute(
            """
            INSERT INTO strategy_versions (strategy_id, version, parameters, change_reason, created_by)
            VALUES ($1, $2, $3, $4, $5)
            """,
            strategy_id,
            next_version,
            json.dumps(parameters),
            change_reason,
            user_id,
        )
        return next_version

    async def list_versions(self, strategy_id: str) -> list[dict[str, Any]]:
        """List all parameter versions for a strategy."""
        rows = await self._pool.fetch(
            "SELECT version, parameters, change_reason, created_at FROM strategy_versions WHERE strategy_id = $1 ORDER BY version DESC",
            strategy_id,
        )
        results = []
        for r in rows:
            results.append({
                "version": r["version"],
                "parameters": json_col(r, "parameters"),
                "change_reason": r.get("change_reason", ""),
                "created_at": str(r["created_at"]) if r.get("created_at") else "",
            })
        return results

    @staticmethod
    def _ts_to_epoch_ms(val: Any) -> int:
        """Convert TIMESTAMPTZ to epoch milliseconds for the DTO."""
        if val is None:
            return 0
        if isinstance(val, int):
            return val
        # datetime object from asyncpg
        return int(val.timestamp() * 1000)

    @staticmethod
    def _to_record(row: asyncpg.Record) -> StrategyRecord:
        # DB schema stores all config in a single `parameters` JSONB column.
        # Extract well-known fields, leave the rest as generic params.
        params = json_col(row, "parameters", default={})
        symbols = params.pop("symbols", [])
        risk_budget = float(params.pop("risk_budget", 50_000))
        max_position_size = int(params.pop("max_position_size", 100))
        return StrategyRecord(
            strategy_id=row["strategy_id"],
            name=row["name"],
            strategy_type=row["strategy_type"],
            symbols=symbols,
            params=params,
            enabled=row.get("is_active", True),
            risk_budget=risk_budget,
            max_position_size=max_position_size,
            created_at=PgStrategyRepository._ts_to_epoch_ms(row.get("created_at")),
            updated_at=PgStrategyRepository._ts_to_epoch_ms(row.get("updated_at")),
        )


class PgUserRepository(UserRepository):
    """asyncpg-backed user repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, user: UserRecord) -> None:
        await self._pool.execute(
            """
            INSERT INTO users (user_id, username, email, role, hashed_password, trading_pin_hash, created_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7)
            """,
            user.user_id,
            user.username,
            user.email,
            user.role,
            user.hashed_password,
            user.trading_pin_hash,
            user.created_at or int(time.time() * 1000),
        )

    async def get_by_id(self, user_id: str) -> UserRecord | None:
        row = await self._pool.fetchrow(
            "SELECT * FROM users WHERE user_id = $1", user_id
        )
        return self._to_record(row) if row else None

    async def get_by_username(self, username: str) -> UserRecord | None:
        row = await self._pool.fetchrow(
            "SELECT * FROM users WHERE username = $1", username
        )
        return self._to_record(row) if row else None

    # Allowlist of columns that can be updated dynamically.
    _USER_UPDATABLE = frozenset({
        "email", "role", "hashed_password", "trading_pin_hash",
    })

    async def update(self, user_id: str, **fields: Any) -> None:
        if not fields:
            return
        sets: list[str] = []
        args: list[Any] = []
        idx = 1
        for key, val in fields.items():
            if key not in self._USER_UPDATABLE:
                raise ValueError(f"Column '{key}' is not updatable on users")
            sets.append(f"{key} = ${idx}")
            args.append(val)
            idx += 1
        args.append(user_id)
        query = f"UPDATE users SET {', '.join(sets)} WHERE id = ${idx}"
        await self._pool.execute(query, *args)

    @staticmethod
    def _to_record(row: asyncpg.Record) -> UserRecord:
        # DB columns: id, username, email, hashed_password, pin_hash,
        #             is_active, is_admin, created_at, updated_at
        role = "admin" if row.get("is_admin") else "trader"
        return UserRecord(
            user_id=str(row["id"]),
            username=row["username"],
            email=row.get("email") or "",
            role=role,
            hashed_password=row.get("hashed_password") or "",
            trading_pin_hash=row.get("pin_hash") or "",
            created_at=row.get("created_at", 0),
        )


# ---------------------------------------------------------------------------
# Stream 2: New repository implementations
# ---------------------------------------------------------------------------


class PgBacktestResultRepository(BacktestResultRepository):
    """asyncpg-backed backtest result repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def save(self, dto: BacktestResultRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO backtest_results (result_uid, strategy_name, config, metrics, equity_curve, trades, status)
               VALUES ($1,$2,$3,$4,$5,$6,$7) RETURNING id""",
            dto.result_uid, dto.strategy_name, json.dumps(dto.config),
            json.dumps(dto.metrics), json.dumps(dto.equity_curve),
            json.dumps(dto.trades), dto.status,
        )
        return int(row["id"])

    async def get_by_uid(self, uid: str) -> BacktestResultRecord | None:
        row = await self._pool.fetchrow("SELECT * FROM backtest_results WHERE result_uid = $1", uid)
        if not row:
            return None
        return self._to_record(row)

    async def list_recent(self, limit: int = 20) -> list[BacktestResultRecord]:
        rows = await self._pool.fetch("SELECT * FROM backtest_results ORDER BY created_at DESC LIMIT $1", limit)
        return [self._to_record(r) for r in rows]

    @staticmethod
    def _to_record(row: asyncpg.Record) -> BacktestResultRecord:
        return BacktestResultRecord(
            id=row["id"],
            result_uid=row["result_uid"],
            strategy_name=row.get("strategy_name", ""),
            config=json_col(row, "config"),
            metrics=json_col(row, "metrics"),
            equity_curve=json_col(row, "equity_curve", default=[]),
            trades=json_col(row, "trades", default=[]),
            status=row["status"],
            created_at=row.get("created_at"),
        )


class PgWalkForwardResultRepository(WalkForwardResultRepository):
    """asyncpg-backed walk-forward result repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def save(self, dto: WalkForwardResultRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO walk_forward_results (result_uid, strategy_name, config, windows, aggregated_metrics, status)
               VALUES ($1,$2,$3,$4,$5,$6) RETURNING id""",
            dto.result_uid, dto.strategy_name, json.dumps(dto.config),
            json.dumps(dto.windows), json.dumps(dto.aggregated_metrics), dto.status,
        )
        return int(row["id"])

    async def get_by_uid(self, uid: str) -> WalkForwardResultRecord | None:
        row = await self._pool.fetchrow("SELECT * FROM walk_forward_results WHERE result_uid = $1", uid)
        if not row:
            return None
        return self._to_record(row)

    async def list_recent(self, limit: int = 20) -> list[WalkForwardResultRecord]:
        rows = await self._pool.fetch("SELECT * FROM walk_forward_results ORDER BY created_at DESC LIMIT $1", limit)
        return [self._to_record(r) for r in rows]

    @staticmethod
    def _to_record(row: asyncpg.Record) -> WalkForwardResultRecord:
        return WalkForwardResultRecord(
            id=row["id"],
            result_uid=row["result_uid"],
            strategy_name=row.get("strategy_name", ""),
            config=json_col(row, "config"),
            windows=json_col(row, "windows", default=[]),
            aggregated_metrics=json_col(row, "aggregated_metrics"),
            status=row["status"],
            created_at=row.get("created_at"),
        )


class PgPaperTradingSessionRepository(PaperTradingSessionRepository):
    """asyncpg-backed paper trading session repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def save(self, dto: PaperTradingSessionRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO paper_trading_sessions (session_uid, strategy_name, symbols, status, portfolio, initial_capital)
               VALUES ($1,$2,$3,$4,$5,$6) RETURNING id""",
            dto.session_uid, dto.strategy_name, json.dumps(dto.symbols),
            dto.status, json.dumps(dto.portfolio), dto.initial_capital,
        )
        return int(row["id"])

    async def get_by_uid(self, uid: str) -> PaperTradingSessionRecord | None:
        row = await self._pool.fetchrow("SELECT * FROM paper_trading_sessions WHERE session_uid = $1", uid)
        if not row:
            return None
        return self._to_record(row)

    async def update_status(self, session_uid: str, status: str, portfolio: dict | None = None) -> None:
        if portfolio is not None:
            await self._pool.execute(
                "UPDATE paper_trading_sessions SET status=$1, portfolio=$2, stopped_at=NOW() WHERE session_uid=$3",
                status, json.dumps(portfolio), session_uid,
            )
        else:
            await self._pool.execute(
                "UPDATE paper_trading_sessions SET status=$1, stopped_at=NOW() WHERE session_uid=$2",
                status, session_uid,
            )

    async def list_sessions(self, status: str | None = None, limit: int = 20) -> list[PaperTradingSessionRecord]:
        if status:
            rows = await self._pool.fetch(
                "SELECT * FROM paper_trading_sessions WHERE status=$1 ORDER BY started_at DESC LIMIT $2", status, limit,
            )
        else:
            rows = await self._pool.fetch(
                "SELECT * FROM paper_trading_sessions ORDER BY started_at DESC LIMIT $1", limit,
            )
        return [self._to_record(r) for r in rows]

    @staticmethod
    def _to_record(row: asyncpg.Record) -> PaperTradingSessionRecord:
        return PaperTradingSessionRecord(
            id=row["id"],
            session_uid=row["session_uid"],
            strategy_name=row.get("strategy_name", ""),
            symbols=json_col(row, "symbols", default=[]),
            status=row["status"],
            portfolio=json_col(row, "portfolio"),
            initial_capital=float(row.get("initial_capital", 1_000_000.0)),
            started_at=row.get("started_at"),
            stopped_at=row.get("stopped_at"),
        )


class PgMonteCarloResultRepository(MonteCarloResultRepository):
    """asyncpg-backed Monte Carlo result repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def save(self, dto: MonteCarloResultRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO monte_carlo_results (result_uid, backtest_id, config, result, status)
               VALUES ($1,$2,$3,$4,$5) RETURNING id""",
            dto.result_uid, dto.backtest_id, json.dumps(dto.config), json.dumps(dto.result), dto.status,
        )
        return int(row["id"])

    async def get_by_uid(self, uid: str) -> MonteCarloResultRecord | None:
        row = await self._pool.fetchrow("SELECT * FROM monte_carlo_results WHERE result_uid = $1", uid)
        if not row:
            return None
        return self._to_record(row)

    async def list_recent(self, limit: int = 20) -> list[MonteCarloResultRecord]:
        rows = await self._pool.fetch("SELECT * FROM monte_carlo_results ORDER BY created_at DESC LIMIT $1", limit)
        return [self._to_record(r) for r in rows]

    @staticmethod
    def _to_record(row: asyncpg.Record) -> MonteCarloResultRecord:
        return MonteCarloResultRecord(
            id=row["id"],
            result_uid=row["result_uid"],
            backtest_id=row.get("backtest_id"),
            config=json_col(row, "config"),
            result=json_col(row, "result"),
            status=row["status"],
            created_at=row.get("created_at"),
        )


class PgRiskSnapshotRepository(RiskSnapshotRepository):
    """asyncpg-backed risk snapshot repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def save(self, dto: RiskSnapshotRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO risk_snapshots (snapshot_uid, var_result, stress_result, concentration, correlations)
               VALUES ($1,$2,$3,$4,$5) RETURNING id""",
            dto.snapshot_uid, json.dumps(dto.var_result), json.dumps(dto.stress_result),
            json.dumps(dto.concentration), json.dumps(dto.correlations),
        )
        return int(row["id"])

    async def get_by_uid(self, uid: str) -> RiskSnapshotRecord | None:
        row = await self._pool.fetchrow("SELECT * FROM risk_snapshots WHERE snapshot_uid = $1", uid)
        if not row:
            return None
        return self._to_record(row)

    async def list_recent(self, limit: int = 20) -> list[RiskSnapshotRecord]:
        rows = await self._pool.fetch("SELECT * FROM risk_snapshots ORDER BY timestamp DESC LIMIT $1", limit)
        return [self._to_record(r) for r in rows]

    @staticmethod
    def _to_record(row: asyncpg.Record) -> RiskSnapshotRecord:
        return RiskSnapshotRecord(
            id=row["id"],
            snapshot_uid=row["snapshot_uid"],
            timestamp=row.get("timestamp"),
            var_result=json_col(row, "var_result"),
            stress_result=json_col(row, "stress_result"),
            concentration=json_col(row, "concentration"),
            correlations=json_col(row, "correlations"),
        )


class PgPerformanceReportRepository(PerformanceReportRepository):
    """asyncpg-backed performance report repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def save(self, dto: PerformanceReportRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO performance_reports (report_uid, period, attribution, monthly, by_strategy)
               VALUES ($1,$2,$3,$4,$5) RETURNING id""",
            dto.report_uid, dto.period, json.dumps(dto.attribution),
            json.dumps(dto.monthly), json.dumps(dto.by_strategy),
        )
        return int(row["id"])

    async def get_by_uid(self, uid: str) -> PerformanceReportRecord | None:
        row = await self._pool.fetchrow("SELECT * FROM performance_reports WHERE report_uid = $1", uid)
        if not row:
            return None
        return self._to_record(row)

    async def list_recent(self, limit: int = 20) -> list[PerformanceReportRecord]:
        rows = await self._pool.fetch("SELECT * FROM performance_reports ORDER BY created_at DESC LIMIT $1", limit)
        return [self._to_record(r) for r in rows]

    @staticmethod
    def _to_record(row: asyncpg.Record) -> PerformanceReportRecord:
        return PerformanceReportRecord(
            id=row["id"],
            report_uid=row["report_uid"],
            period=row.get("period", ""),
            attribution=json_col(row, "attribution"),
            monthly=json_col(row, "monthly"),
            by_strategy=json_col(row, "by_strategy"),
            created_at=row.get("created_at"),
        )


class PgTradeLogRepository(TradeLogRepository):
    """asyncpg-backed trade log repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, dto: TradeLogRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO trade_log (order_id, trade_id, timestamp, symbol, exchange, segment, side, quantity,
                fill_price, order_type, status, strategy_id, strategy_name, total_charges, net_value)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15) RETURNING id""",
            dto.order_id, dto.trade_id, dto.timestamp, dto.symbol, dto.exchange,
            dto.segment, dto.side, dto.quantity, dto.fill_price, dto.order_type,
            dto.status, dto.strategy_id, dto.strategy_name, dto.total_charges, dto.net_value,
        )
        return int(row["id"])

    # Allowlist of filterable columns for trade_log queries.
    _TRADE_FILTER_COLS = frozenset({"symbol", "strategy_id"})

    async def list_trades(
        self, *, symbol: str | None = None, strategy_id: str | None = None, limit: int = 100,
    ) -> list[TradeLogRecord]:
        clauses: list[str] = []
        args: list[Any] = []
        idx = 1
        for col, val in [("symbol", symbol), ("strategy_id", strategy_id)]:
            if val is not None and col in self._TRADE_FILTER_COLS:
                clauses.append(f"{col} = ${idx}")
                args.append(val)
                idx += 1
        where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        query = f"SELECT * FROM trade_log{where_sql} ORDER BY timestamp DESC LIMIT ${idx}"
        args.append(limit)
        rows = await self._pool.fetch(query, *args)
        return [self._to_record(r) for r in rows]

    async def aggregate_monthly_pnl(self) -> list[dict]:
        """Return monthly P&L aggregation from the trade_log table."""
        rows = await self._pool.fetch(
            """
            SELECT
                EXTRACT(YEAR  FROM timestamp)::int AS year,
                EXTRACT(MONTH FROM timestamp)::int AS month,
                COALESCE(SUM(net_value), 0)         AS pnl,
                COUNT(*)::int                       AS trade_count
            FROM trade_log
            GROUP BY year, month
            ORDER BY year, month
            """
        )
        return [dict(r) for r in rows]

    async def aggregate_by_strategy(self) -> list[dict]:
        """Return per-strategy P&L summary from the trade_log table."""
        rows = await self._pool.fetch(
            """
            SELECT
                strategy_id,
                COALESCE(SUM(net_value), 0)   AS total_pnl,
                COUNT(*)::int                 AS trade_count,
                ROUND(
                    CAST(
                        SUM(CASE WHEN net_value > 0 THEN 1 ELSE 0 END)::float /
                        NULLIF(COUNT(*), 0)
                    AS numeric), 4
                )                             AS win_rate
            FROM trade_log
            GROUP BY strategy_id
            ORDER BY total_pnl DESC
            """
        )
        return [dict(r) for r in rows]

    @staticmethod
    def _to_record(row: asyncpg.Record) -> TradeLogRecord:
        return TradeLogRecord(
            id=row["id"],
            order_id=row.get("order_id", ""),
            trade_id=row.get("trade_id", ""),
            timestamp=row.get("timestamp"),
            symbol=row.get("symbol", ""),
            exchange=row.get("exchange", "NSE"),
            segment=row.get("segment", "EQ"),
            side=row.get("side", ""),
            quantity=int(row.get("quantity", 0)),
            fill_price=float(row.get("fill_price", 0.0)),
            order_type=row.get("order_type", "MARKET"),
            status=row.get("status", ""),
            strategy_id=row.get("strategy_id", ""),
            strategy_name=row.get("strategy_name", ""),
            total_charges=float(row.get("total_charges", 0.0)),
            net_value=float(row.get("net_value", 0.0)),
            created_at=row.get("created_at"),
        )


class PgMarginSnapshotRepository(MarginSnapshotRepository):
    """asyncpg-backed margin snapshot repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, dto: MarginSnapshotRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO margin_snapshot (broker, total_available, total_used, utilization_pct, by_strategy, by_segment)
               VALUES ($1,$2,$3,$4,$5,$6) RETURNING id""",
            dto.broker, dto.total_available, dto.total_used,
            dto.utilization_pct, json.dumps(dto.by_strategy), json.dumps(dto.by_segment),
        )
        return int(row["id"])

    async def list_recent(self, limit: int = 20) -> list[MarginSnapshotRecord]:
        rows = await self._pool.fetch("SELECT * FROM margin_snapshot ORDER BY timestamp DESC LIMIT $1", limit)
        return [self._to_record(r) for r in rows]

    @staticmethod
    def _to_record(row: asyncpg.Record) -> MarginSnapshotRecord:
        return MarginSnapshotRecord(
            id=row["id"],
            timestamp=row.get("timestamp"),
            broker=row.get("broker", ""),
            total_available=float(row.get("total_available", 0.0)),
            total_used=float(row.get("total_used", 0.0)),
            utilization_pct=float(row.get("utilization_pct", 0.0)),
            by_strategy=json_col(row, "by_strategy"),
            by_segment=json_col(row, "by_segment"),
        )


class PgFillRepository(FillRepository):
    """asyncpg-backed fill repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, dto: FillRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO fills (fill_id, order_id, strategy_id, symbol, side, quantity, price_paisa, timestamp, broker_fill_id)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING id""",
            dto.fill_id, dto.order_id, dto.strategy_id or None, dto.symbol, dto.side,
            dto.quantity, dto.price_paisa, dto.timestamp, dto.broker_fill_id,
        )
        return int(row["id"])

    async def get_by_order_id(self, order_id: str) -> list[FillRecord]:
        rows = await self._pool.fetch("SELECT * FROM fills WHERE order_id = $1 ORDER BY timestamp", order_id)
        return [self._to_fill(r) for r in rows]

    async def get_by_order_ids(self, order_ids: list[str]) -> dict[str, list[FillRecord]]:
        """Batch-fetch fills for multiple orders -- single round-trip."""
        if not order_ids:
            return {}
        rows = await self._pool.fetch(
            "SELECT * FROM fills WHERE order_id = ANY($1::text[]) ORDER BY timestamp",
            order_ids,
        )
        result: dict[str, list[FillRecord]] = {oid: [] for oid in order_ids}
        for r in rows:
            oid = r["order_id"]
            if oid in result:
                result[oid].append(self._to_fill(r))
        return result

    async def list_recent(self, limit: int = 50) -> list[FillRecord]:
        rows = await self._pool.fetch("SELECT * FROM fills ORDER BY timestamp DESC LIMIT $1", limit)
        return [self._to_fill(r) for r in rows]

    @staticmethod
    def _to_fill(r: asyncpg.Record) -> FillRecord:
        return FillRecord(
            id=r["id"], fill_id=r["fill_id"], order_id=r["order_id"],
            strategy_id=r.get("strategy_id", ""),
            symbol=r["symbol"], side=r["side"], quantity=r["quantity"],
            price_paisa=r["price_paisa"], timestamp=r.get("timestamp"),
            broker_fill_id=r.get("broker_fill_id", ""),
        )


class PgInstrumentRepository(InstrumentRepository):
    """asyncpg-backed instrument master repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def get_by_symbol(
        self, symbol: str, exchange: str = "NSE", segment: str = "EQ",
    ) -> InstrumentRecord | None:
        row = await self._pool.fetchrow(
            "SELECT * FROM instruments WHERE symbol=$1 AND exchange=$2 AND segment=$3 AND is_active=TRUE",
            symbol, exchange, segment,
        )
        return self._to_record(row) if row else None

    async def get_fo_instrument(
        self,
        symbol: str,
        expiry_date: Any,
        strike_price: float | None = None,
        option_type: str | None = None,
    ) -> InstrumentRecord | None:
        if strike_price is not None and option_type is not None:
            row = await self._pool.fetchrow(
                "SELECT * FROM instruments WHERE symbol=$1 AND segment='FO'"
                " AND expiry_date=$2 AND strike_price=$3 AND option_type=$4 AND is_active=TRUE",
                symbol, expiry_date, strike_price, option_type,
            )
        else:
            row = await self._pool.fetchrow(
                "SELECT * FROM instruments WHERE symbol=$1 AND segment='FO' AND expiry_date=$2 AND strike_price IS NULL AND is_active=TRUE",
                symbol, expiry_date,
            )
        return self._to_record(row) if row else None

    async def list_active(
        self, *, segment: str | None = None, limit: int = 500,
    ) -> list[InstrumentRecord]:
        if segment:
            rows = await self._pool.fetch(
                "SELECT * FROM instruments WHERE is_active=TRUE AND segment=$1 ORDER BY symbol LIMIT $2",
                segment, limit,
            )
        else:
            rows = await self._pool.fetch(
                "SELECT * FROM instruments WHERE is_active=TRUE ORDER BY symbol LIMIT $1",
                limit,
            )
        return [self._to_record(r) for r in rows]

    async def upsert(self, record: InstrumentRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO instruments (symbol, exchange, segment, lot_size, tick_size,
                circuit_limit_pct, expiry_date, strike_price, option_type, sector, isin, is_active)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)
               ON CONFLICT (symbol, exchange, segment, expiry_date, strike_price, option_type)
               DO UPDATE SET lot_size=$4, tick_size=$5, circuit_limit_pct=$6,
                sector=$10, isin=$11, is_active=$12, updated_at=NOW()
               RETURNING instrument_id""",
            record.symbol, record.exchange, record.segment, record.lot_size,
            record.tick_size, record.circuit_limit_pct, record.expiry_date,
            record.strike_price, record.option_type, record.sector, record.isin,
            record.is_active,
        )
        return row["instrument_id"] if row else 0

    @staticmethod
    def _to_record(r: asyncpg.Record) -> InstrumentRecord:
        return InstrumentRecord(
            instrument_id=r["instrument_id"], symbol=r["symbol"],
            exchange=r["exchange"], segment=r["segment"],
            lot_size=r["lot_size"], tick_size=float(r["tick_size"]),
            circuit_limit_pct=float(r["circuit_limit_pct"]) if r["circuit_limit_pct"] else 20.0,
            expiry_date=r.get("expiry_date"), strike_price=float(r["strike_price"]) if r.get("strike_price") else None,
            option_type=r.get("option_type"), sector=r.get("sector", ""),
            isin=r.get("isin", ""), is_active=r["is_active"],
        )


class PgFundamentalDataRepository(FundamentalDataRepository):
    """asyncpg-backed fundamental data repository."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def get_by_symbol(self, symbol: str) -> FundamentalDataRecord | None:
        row = await self._pool.fetchrow(
            "SELECT * FROM fundamental_data WHERE symbol = $1", symbol,
        )
        return self._to_record(row) if row else None

    async def get_sector_peers(self, sector: str, limit: int = 20) -> list[FundamentalDataRecord]:
        rows = await self._pool.fetch(
            "SELECT * FROM fundamental_data WHERE sector = $1 ORDER BY market_cap DESC NULLS LAST LIMIT $2",
            sector, limit,
        )
        return [self._to_record(r) for r in rows]

    async def upsert(self, record: FundamentalDataRecord) -> int:
        row = await self._pool.fetchrow(
            """INSERT INTO fundamental_data
                (symbol, pe_ratio, pb_ratio, market_cap, sector, industry,
                 earnings_date, dividend_yield, eps, book_value, face_value,
                 high_52w, low_52w)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)
               ON CONFLICT (symbol)
               DO UPDATE SET pe_ratio=$2, pb_ratio=$3, market_cap=$4, sector=$5,
                industry=$6, earnings_date=$7, dividend_yield=$8, eps=$9,
                book_value=$10, face_value=$11, high_52w=$12, low_52w=$13,
                updated_at=NOW()
               RETURNING id""",
            record.symbol, record.pe_ratio, record.pb_ratio, record.market_cap,
            record.sector, record.industry, record.earnings_date,
            record.dividend_yield, record.eps, record.book_value,
            record.face_value, record.high_52w, record.low_52w,
        )
        return row["id"] if row else 0

    async def list_all(self, limit: int = 500) -> list[FundamentalDataRecord]:
        rows = await self._pool.fetch(
            "SELECT * FROM fundamental_data ORDER BY symbol LIMIT $1", limit,
        )
        return [self._to_record(r) for r in rows]

    @staticmethod
    def _to_record(r: asyncpg.Record) -> FundamentalDataRecord:
        return FundamentalDataRecord(
            id=r["id"], symbol=r["symbol"],
            pe_ratio=float(r["pe_ratio"]) if r.get("pe_ratio") else None,
            pb_ratio=float(r["pb_ratio"]) if r.get("pb_ratio") else None,
            market_cap=float(r["market_cap"]) if r.get("market_cap") else None,
            sector=r.get("sector", ""), industry=r.get("industry", ""),
            earnings_date=r.get("earnings_date"),
            dividend_yield=float(r["dividend_yield"]) if r.get("dividend_yield") else None,
            eps=float(r["eps"]) if r.get("eps") else None,
            book_value=float(r["book_value"]) if r.get("book_value") else None,
            face_value=float(r["face_value"]) if r.get("face_value") else None,
            high_52w=float(r["high_52w"]) if r.get("high_52w") else None,
            low_52w=float(r["low_52w"]) if r.get("low_52w") else None,
            updated_at=r.get("updated_at"),
        )


# ---------------------------------------------------------------------------
# Bulk Operations
# ---------------------------------------------------------------------------


# Allowlisted tables for bulk operations (prevents injection via table name).
_BULK_ALLOWED_TABLES: frozenset[str] = frozenset({
    "orders", "fills", "strategies", "instruments", "historical_ticks",
    "ohlcv_1m", "ohlcv_5m", "ohlcv_15m", "ohlcv_1h", "ohlcv_daily",
    "fundamental_data", "backtest_results", "trade_journal",
    "risk_snapshots", "margin_snapshots", "performance_reports",
})

# Allowlisted columns per table (subset — extend as needed).
_BULK_ALLOWED_COLUMNS: dict[str, frozenset[str]] = {
    "orders": frozenset({
        "order_id", "symbol", "side", "quantity", "price_paisa",
        "order_type", "status", "user_id", "strategy_id",
        "broker_order_id", "created_at",
    }),
    "fills": frozenset({
        "fill_id", "order_id", "strategy_id", "symbol", "side",
        "quantity", "price_paisa", "timestamp", "broker_fill_id",
    }),
    "instruments": frozenset({
        "symbol", "exchange", "segment", "lot_size", "tick_size",
        "circuit_limit_pct", "expiry_date", "strike_price",
        "option_type", "sector", "isin", "is_active",
    }),
}


class PgBulkRepository(BulkRepository):
    """asyncpg-backed bulk operations using COPY protocol."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def bulk_insert(
        self,
        table: str,
        columns: list[str],
        records: list[tuple[Any, ...]],
    ) -> int:
        """Insert rows via asyncpg copy_records_to_table (COPY protocol)."""
        if not records:
            return 0
        self._validate(table, columns)
        async with self._pool.acquire() as conn:
            result = await conn.copy_records_to_table(
                table,
                columns=columns,
                records=records,
            )
            # copy_records_to_table returns "COPY <N>"
            return int(result.split()[-1]) if result else len(records)

    async def bulk_upsert(
        self,
        table: str,
        columns: list[str],
        records: list[tuple[Any, ...]],
        conflict_columns: list[str],
    ) -> int:
        """Upsert via INSERT ... ON CONFLICT DO UPDATE in batches."""
        if not records:
            return 0
        self._validate(table, columns)
        for c in conflict_columns:
            if c not in (allowed := _BULK_ALLOWED_COLUMNS.get(table, frozenset())):
                msg = f"Conflict column '{c}' not allowed for table '{table}' (allowed: {allowed})"
                raise ValueError(msg)

        update_cols = [c for c in columns if c not in conflict_columns]
        placeholders = ", ".join(f"${i + 1}" for i in range(len(columns)))
        conflict_str = ", ".join(conflict_columns)
        update_str = ", ".join(f"{c} = EXCLUDED.{c}" for c in update_cols)
        sql = (
            f"INSERT INTO {table} ({', '.join(columns)}) "  # noqa: S608
            f"VALUES ({placeholders}) "
            f"ON CONFLICT ({conflict_str}) DO UPDATE SET {update_str}"
        )

        count = 0
        batch_size = 500
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                for i in range(0, len(records), batch_size):
                    batch = records[i : i + batch_size]
                    for rec in batch:
                        await conn.execute(sql, *rec)
                        count += 1
        return count

    @staticmethod
    def _validate(table: str, columns: list[str]) -> None:
        """Guard against SQL injection in table/column names."""
        if table not in _BULK_ALLOWED_TABLES:
            msg = f"Table '{table}' not in bulk allowlist"
            raise ValueError(msg)
        allowed = _BULK_ALLOWED_COLUMNS.get(table)
        if allowed:
            for c in columns:
                if c not in allowed:
                    msg = f"Column '{c}' not allowed for table '{table}'"
                    raise ValueError(msg)

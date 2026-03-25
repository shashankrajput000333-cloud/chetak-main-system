"""Concrete SystemService — health checks, dashboard summary, pipeline status."""
from __future__ import annotations

import logging
from typing import Any

import orjson

from chetak_config_common.clock import now_ms

from ...core.redis_keys import RedisKeys as K
from ...repositories.base import FillRepository, OrderRepository, StrategyRepository
from ..base import RedisReader, SystemHealthResult, SystemService

logger = logging.getLogger(__name__)


class SystemServiceImpl(SystemService):
    """System health and dashboard aggregation.

    Repos are injected for dashboard queries.  DB pool and Redis reader
    are injected for health checks.
    """

    def __init__(
        self,
        db_pool: Any = None,
        redis_reader: RedisReader | None = None,
        oms_gateway: Any = None,
        strategy_repo: StrategyRepository | None = None,
        order_repo: OrderRepository | None = None,
        fill_repo: FillRepository | None = None,
        kafka_producer: Any = None,
    ) -> None:
        self._pool = db_pool
        self._redis = redis_reader
        self._gateway = oms_gateway
        self._strategy_repo = strategy_repo
        self._order_repo = order_repo
        self._fill_repo = fill_repo
        self._kafka_producer = kafka_producer

    async def get_health(self) -> SystemHealthResult:
        db_ok = False
        redis_ok = False
        kafka_ok = False
        details: dict[str, Any] = {}

        # Check database
        if self._pool is not None:
            try:
                pool_size = getattr(self._pool, "get_size", lambda: 0)()
                pool_free = getattr(self._pool, "get_idle_size", lambda: 0)()
                db_ok = pool_size > 0
                details["database"] = {"pool_size": pool_size, "pool_free": pool_free}
            except Exception:
                pass

        # Check Redis
        if self._redis is not None:
            try:
                # Attempt a simple key read to verify connectivity
                await self._redis.get(0, "__health_check__")
                redis_ok = True
            except Exception:
                pass

        # Check Kafka — producer is initialized in main.py lifespan via _kafka_connect()
        if self._kafka_producer is not None:
            kafka_ok = True
            details["kafka"] = {"status": "connected"}
        else:
            details["kafka"] = {"status": "disconnected"}

        # Determine overall status
        if db_ok and redis_ok:
            overall = "healthy"
        elif db_ok or redis_ok:
            overall = "degraded"
        else:
            overall = "down"

        return SystemHealthResult(
            overall=overall,
            database=db_ok,
            redis=redis_ok,
            kafka=kafka_ok,
            services={"oms": self._gateway is not None},
            details=details,
        )

    async def get_dashboard_summary(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "strategies": {"total": 0, "enabled": 0},
            "orders": {"total": 0, "open": 0, "filled": 0},
            "positions": {"total": 0},
            "kill_switch": {"triggered": False},
            "timestamp": 0,
        }

        # Strategies
        if self._strategy_repo is not None:
            try:
                all_strats = await self._strategy_repo.list_strategies()
                enabled = [s for s in all_strats if s.enabled]
                result["strategies"] = {"total": len(all_strats), "enabled": len(enabled)}
            except Exception:
                logger.debug("Dashboard: strategy query failed", exc_info=True)

        # Orders
        if self._order_repo is not None:
            try:
                orders = await self._order_repo.list_orders(limit=1000)
                open_orders = [o for o in orders if o.status in ("new", "submitted", "partial")]
                filled = [o for o in orders if o.status == "filled"]
                result["orders"] = {
                    "total": len(orders),
                    "open": len(open_orders),
                    "filled": len(filled),
                }
            except Exception:
                logger.debug("Dashboard: order query failed", exc_info=True)

        # Positions (from fills)
        if self._fill_repo is not None:
            try:
                fills = await self._fill_repo.list_recent(limit=10_000)
                symbols = set()
                for f in fills:
                    if f.quantity > 0:
                        symbols.add(f.symbol)
                result["positions"] = {"total": len(symbols)}
            except Exception:
                logger.debug("Dashboard: fill query failed", exc_info=True)

        # Kill switch
        if self._gateway is not None:
            try:
                ks = getattr(self._gateway, "_kill_switch", None)
                if ks is not None:
                    result["kill_switch"] = {"triggered": getattr(ks, "triggered", False)}
            except Exception:
                pass

        result["timestamp"] = now_ms()

        # --- KPI metrics for frontend KPICards widget ---
        kpi: dict[str, float] = {
            "today_pnl": 0.0, "total_equity": 0.0,
            "win_rate": 0.0, "sharpe_ratio": 0.0,
        }
        if self._redis is not None:
            kpi = await self._compute_kpi_metrics()
        result["kpi"] = kpi

        return result

    async def _compute_kpi_metrics(self) -> dict[str, float]:
        """Compute KPI metrics from Redis performance snapshots.

        Reads engine:daily_pnl (today's P&L) and perf:* snapshots
        (cumulative PnL, win/trade counts, daily returns for Sharpe).
        """
        import os

        today_pnl = 0.0
        cumulative_pnl = 0.0
        total_wins = 0
        total_trades_count = 0
        daily_pnls: list[float] = []

        assert self._redis is not None  # caller checks

        # Today's P&L — written by brain every 5s (30s TTL, expires when brain stops)
        try:
            raw = await self._redis.get(2, "engine:daily_pnl")
            if raw:
                today_pnl = float(raw)
        except Exception:
            logger.debug("KPI: engine:daily_pnl read failed", exc_info=True)

        # Fallback: if engine:daily_pnl expired, sum today's perf snapshots
        if today_pnl == 0.0:
            from datetime import date as _date

            today_str = _date.today().isoformat()
            try:
                keys = await self._redis.scan_keys(2, f"perf:*:{today_str}")
                for key in keys:
                    raw = await self._redis.get(2, key)
                    if raw:
                        snap = orjson.loads(raw)
                        today_pnl += float(snap.get("total_pnl", 0.0))
            except Exception:
                logger.debug("KPI: today perf snapshot fallback failed", exc_info=True)

        # Aggregate from perf snapshots: perf:{strategy_id}:{YYYY-MM-DD}
        try:
            keys = await self._redis.scan_keys(2, "perf:*")
            for key in keys:
                parts = key.split(":")
                # Only daily snapshots (3 parts, date-shaped last segment)
                if len(parts) != 3 or len(parts[2]) != 10 or not parts[2][0].isdigit():
                    continue
                raw = await self._redis.get(2, key)
                if not raw:
                    continue
                snap = orjson.loads(raw)
                pnl = float(snap.get("total_pnl", 0.0))
                cumulative_pnl += pnl
                daily_pnls.append(pnl)
                total_wins += int(snap.get("wins", snap.get("win_count", 0)))
                total_trades_count += int(snap.get("trades", snap.get("trade_count", 0)))
        except Exception:
            logger.debug("KPI: perf snapshot aggregation failed", exc_info=True)

        paper_capital = float(os.environ.get("PAPER_CAPITAL", "10000"))
        total_equity = paper_capital + cumulative_pnl

        win_rate = 0.0
        if total_trades_count > 0:
            win_rate = round(total_wins / total_trades_count * 100, 1)

        sharpe_ratio = 0.0
        if len(daily_pnls) >= 2 and total_equity > 0:
            # Normalize daily PnLs to returns (fraction of equity)
            daily_returns = [p / max(total_equity, 1.0) for p in daily_pnls]
            from .analytics_math import sharpe

            sharpe_ratio = sharpe(daily_returns)

        return {
            "today_pnl": round(today_pnl, 2),
            "total_equity": round(total_equity, 2),
            "win_rate": win_rate,
            "sharpe_ratio": round(sharpe_ratio, 2),
        }

    async def get_pipeline_status(self, date: str) -> dict[str, Any]:
        """Read task execution records from Redis DB 3 for the given date.

        Returns all task records with a summary of completed/failed/skipped counts.
        """
        key = K.Cache.pipeline_tasks(date)
        tasks: list[dict[str, Any]] = []

        if self._redis is not None:
            try:
                raw_items = await self._redis.lrange(3, key, 0, -1)
                for raw in raw_items:
                    try:
                        record = orjson.loads(raw)
                        tasks.append(record)
                    except Exception:
                        logger.debug("Skipping unparseable pipeline task record")
            except Exception:
                logger.warning("Failed to read pipeline status from Redis", exc_info=True)

        # Compute summary counts
        completed = sum(1 for t in tasks if t.get("status") == "completed")
        failed = sum(1 for t in tasks if t.get("status") == "failed")
        skipped = sum(1 for t in tasks if t.get("status") == "skipped")
        revoked = sum(1 for t in tasks if t.get("status") == "revoked")

        return {
            "date": date,
            "tasks": tasks,
            "summary": {
                "total": len(tasks),
                "completed": completed,
                "failed": failed,
                "skipped": skipped,
                "revoked": revoked,
            },
        }

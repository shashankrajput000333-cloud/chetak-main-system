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
    ) -> None:
        self._pool = db_pool
        self._redis = redis_reader
        self._gateway = oms_gateway
        self._strategy_repo = strategy_repo
        self._order_repo = order_repo
        self._fill_repo = fill_repo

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

        # Check Kafka status from Redis
        if self._redis is not None:
            try:
                raw = await self._redis.get(2, "kafka:status")
                if raw:
                    kafka_ok = True
                    details["kafka"] = {"status": "connected"}
            except Exception:
                pass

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
        return result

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

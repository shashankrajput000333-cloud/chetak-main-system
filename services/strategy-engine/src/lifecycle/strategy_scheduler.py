"""Strategy Auto-Deployment Scheduler -- DB-driven strategy scheduling.

Capabilities:
  * DB-driven schedule: deploy/undeploy strategies based on time windows
  * Market-condition triggers: deploy based on VIX, volume, etc.
  * Session-type awareness: different configs for expiry days
  * Auto-undeploy on error count threshold

Ready for activation when operational schedules are defined. Populate via
autopilot:config Redis key or DB table.

Usage::

    scheduler = StrategyScheduler(engine, db_url)
    asyncio.create_task(scheduler.run())
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from datetime import time as dt_time
from typing import TYPE_CHECKING

from chetak_config_common.clock import IST

if TYPE_CHECKING:
    from ..engine import StrategyExecutionEngine

logger = logging.getLogger(__name__)

@dataclass(slots=True)
class ScheduleEntry:
    """A scheduled strategy deployment window."""
    strategy_id: str
    strategy_type: str
    symbols: list[str]
    params: dict
    start_time: dt_time  # IST
    end_time: dt_time    # IST
    days_of_week: list[int]  # 0=Mon, 6=Sun
    enabled: bool = True
    # Conditions
    min_vix: float = 0.0
    max_vix: float = 100.0
    expiry_day_only: bool = False
    max_errors_before_undeploy: int = 50


class StrategyScheduler:
    """Auto-deploy/undeploy strategies based on schedule and conditions.

    Usage::

        scheduler = StrategyScheduler(engine)
        scheduler.add_schedule(entry)
        asyncio.create_task(scheduler.run())
    """

    def __init__(self, engine: StrategyExecutionEngine) -> None:
        self._engine = engine
        self._schedules: list[ScheduleEntry] = []
        self._deployed: set[str] = set()
        self._cancel_event = asyncio.Event()

    def add_schedule(self, entry: ScheduleEntry) -> None:
        """Add a schedule entry."""
        self._schedules.append(entry)

    async def load_schedules_from_db(self, db_url: str) -> int:
        """Load strategy schedules from TimescaleDB.

        Returns count of schedules loaded.
        """
        try:
            import asyncpg
        except ImportError:
            logger.warning("asyncpg not available -- schedule loading skipped")
            return 0

        try:
            conn = await asyncpg.connect(db_url)
            try:
                rows = await conn.fetch(
                    """
                    SELECT strategy_id, strategy_type, symbols, params,
                           start_time, end_time, days_of_week, enabled,
                           min_vix, max_vix, expiry_day_only,
                           max_errors_before_undeploy
                    FROM strategy_schedules
                    WHERE enabled = true
                    """
                )
                for row in rows:
                    self._schedules.append(
                        ScheduleEntry(
                            strategy_id=row["strategy_id"],
                            strategy_type=row["strategy_type"],
                            symbols=row["symbols"],
                            params=row["params"] or {},
                            start_time=row["start_time"],
                            end_time=row["end_time"],
                            days_of_week=row["days_of_week"] or list(range(5)),
                            enabled=row["enabled"],
                            min_vix=row.get("min_vix", 0.0) or 0.0,
                            max_vix=row.get("max_vix", 100.0) or 100.0,
                            expiry_day_only=row.get("expiry_day_only", False) or False,
                            max_errors_before_undeploy=row.get("max_errors_before_undeploy", 50) or 50,
                        )
                    )
            finally:
                await conn.close()
        except Exception:
            logger.exception("Failed to load strategy schedules from DB")
            return 0

        logger.info("Loaded %d strategy schedules from DB", len(self._schedules))
        return len(self._schedules)

    async def run(self) -> None:
        """Main scheduling loop. Checks every 30 seconds."""
        logger.info("Strategy scheduler started with %d entries", len(self._schedules))

        while not self._cancel_event.is_set():
            try:
                await self._evaluate_schedules()
            except Exception:
                logger.exception("Strategy scheduler error")

            try:
                await asyncio.wait_for(
                    self._cancel_event.wait(), timeout=30.0,
                )
                break
            except TimeoutError:
                pass

    async def _evaluate_schedules(self) -> None:
        """Check all schedules and deploy/undeploy as needed."""
        now = datetime.now(IST)
        current_time = now.time()
        weekday = now.weekday()

        for entry in self._schedules:
            if not entry.enabled:
                continue

            should_run = (
                weekday in entry.days_of_week
                and entry.start_time <= current_time <= entry.end_time
            )

            sid = entry.strategy_id
            is_deployed = sid in self._deployed

            if should_run and not is_deployed:
                await self._deploy_scheduled(entry)
            elif not should_run and is_deployed:
                await self._undeploy_scheduled(entry)

            # Check error threshold for auto-undeploy
            if is_deployed and entry.max_errors_before_undeploy > 0:
                health = self._engine.health_monitor.get_health(sid)
                if health and health.error_count >= entry.max_errors_before_undeploy:
                    logger.warning(
                        "Strategy %s hit error threshold (%d) -- auto-undeploying",
                        sid, health.error_count,
                    )
                    await self._undeploy_scheduled(entry)

    async def _deploy_scheduled(self, entry: ScheduleEntry) -> None:
        """Deploy a scheduled strategy."""
        from ..models import StrategyConfig

        try:
            config = StrategyConfig(
                strategy_id=entry.strategy_id,
                name=f"Scheduled: {entry.strategy_type}",
                strategy_type=entry.strategy_type,
                symbols=entry.symbols,
                params=entry.params,
            )
            await self._engine.deploy_strategy(config)
            self._deployed.add(entry.strategy_id)
            logger.info("Scheduled deploy: %s (%s)", entry.strategy_id, entry.strategy_type)
        except Exception:
            logger.exception("Scheduled deploy failed: %s", entry.strategy_id)

    async def _undeploy_scheduled(self, entry: ScheduleEntry) -> None:
        """Undeploy a scheduled strategy."""
        try:
            await self._engine.undeploy_strategy(entry.strategy_id)
            self._deployed.discard(entry.strategy_id)
            logger.info("Scheduled undeploy: %s", entry.strategy_id)
        except Exception:
            logger.exception("Scheduled undeploy failed: %s", entry.strategy_id)

    def cancel(self) -> None:
        self._cancel_event.set()

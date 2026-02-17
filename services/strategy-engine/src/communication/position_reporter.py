"""PositionReporter -- publish position state to Pod 5 for API exposure.

Periodically writes a JSON snapshot of all strategy positions to a Redis
hash so the Backend API (Pod 5) can serve them to the frontend without
querying Pod 6 directly.
"""

from __future__ import annotations

import asyncio
import logging

import orjson
from chetak_infra_common import RedisManager
from redis.asyncio import Redis

from ..positions.portfolio_state import PortfolioState

logger = logging.getLogger(__name__)


class PositionReporter:
    """Periodically report positions to Redis for Backend API.

    Usage::

        reporter = PositionReporter(redis_url, portfolio, interval_sec=5)
        await reporter.start()
        await reporter.stop()
    """

    def __init__(
        self,
        redis_url: str = "",
        portfolio: PortfolioState | None = None,
        interval_sec: float = 5.0,
        redis_manager: RedisManager | None = None,
        redis_db: int = 5,
    ) -> None:
        self._redis_url = redis_url
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._portfolio = portfolio
        self._interval = interval_sec
        self._redis: Redis | None = None
        self._task: asyncio.Task | None = None
        self._shutdown = asyncio.Event()

    async def start(self) -> None:
        if self._redis_manager:
            self._redis = await self._redis_manager.get(self._redis_db, decode_responses=False)
        else:
            self._redis = Redis.from_url(self._redis_url, decode_responses=False)
        self._task = asyncio.create_task(self._report_loop(), name="pos-reporter")

    async def stop(self) -> None:
        self._shutdown.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._redis:
            await self._redis.close()

    async def _report_loop(self) -> None:
        while not self._shutdown.is_set():
            try:
                snapshot = self._portfolio.snapshot()
                payload = orjson.dumps(
                    {
                        "total_exposure": snapshot.total_exposure,
                        "total_pnl": snapshot.total_pnl,
                        "drawdown": snapshot.drawdown,
                        "strategies": [
                            {
                                "strategy_id": s.strategy_id,
                                "positions": s.open_position_count,
                                "exposure": s.total_exposure,
                                "pnl": s.total_pnl,
                            }
                            for s in snapshot.strategies
                        ],
                    }
                )
                if self._redis:
                    await self._redis.set(
                        "engine:positions:snapshot", payload, ex=30
                    )
            except Exception:
                logger.exception("Error reporting positions")

            await asyncio.sleep(self._interval)

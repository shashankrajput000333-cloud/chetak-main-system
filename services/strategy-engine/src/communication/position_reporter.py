"""PositionReporter -- publish position state to Pod 5 for API exposure.

Periodically writes a JSON snapshot of all strategy positions to a Redis
hash so the Backend API (Pod 5) can serve them to the frontend without
querying Pod 6 directly.
"""

from __future__ import annotations

import asyncio
import logging

import orjson
from redis.asyncio import Redis

from chetak_infra_common import RedisManager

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
            await self._redis.aclose()

    async def _report_loop(self) -> None:
        while not self._shutdown.is_set():
            try:
                snapshot = self._portfolio.snapshot()
                payload = orjson.dumps(
                    {
                        "version": 2,
                        "total_exposure": snapshot.total_exposure,
                        "total_pnl": snapshot.total_pnl,
                        "drawdown": snapshot.drawdown,
                        "strategies": self._build_strategy_snapshots(),
                    }
                )
                if self._redis:
                    await self._redis.set(
                        "engine:positions:snapshot", payload, ex=300
                    )
            except Exception:
                logger.exception("Error reporting positions")

            await asyncio.sleep(self._interval)

    def _build_strategy_snapshots(self) -> list[dict]:
        """Build per-strategy snapshots with full position detail for recovery."""
        result: list[dict] = []
        if self._portfolio is None:
            return result
        for sid, mgr in self._portfolio._managers.items():
            positions: list[dict] = []
            for pos in mgr.open_positions:
                positions.append({
                    "symbol": pos.symbol,
                    "side": pos.side.value,
                    "quantity": pos.current_qty,
                    "avg_entry_price": str(pos.avg_entry_price),
                    "realized_pnl": str(pos.realized_pnl),
                    "unrealized_pnl": str(pos.unrealized_pnl),
                    "last_price": pos.last_price,
                    "opened_at": pos.entries[0].timestamp if pos.entries else 0,
                    "entries": [
                        {
                            "fill_price": str(e.fill_price),
                            "quantity": e.quantity,
                            "timestamp": e.timestamp,
                            "order_id": e.order_id,
                        }
                        for e in pos.entries
                    ],
                })
            result.append({
                "strategy_id": sid,
                "positions": positions,
                "exposure": mgr.total_exposure,
                "pnl": mgr.daily_realized_pnl + mgr.total_unrealized_pnl,
                "daily_realized_pnl": str(mgr._daily_realized_pnl),
            })
        return result

"""Performance Store -- persists performance snapshots to Redis.

Survives engine restarts by storing daily performance snapshots
(Sharpe daily_returns, drawdown, trade counts) in Redis with 90-day
retention.  Restores on startup for continuity.

Keys:
    perf:{strategy_id}:{date} -> JSON snapshot (TTL 90 days)
    perf:{strategy_id}:daily_returns -> JSON array of daily returns (TTL 90 days)
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from chetak_infra_common import RedisManager

logger = logging.getLogger(__name__)

__all__ = ["PerformanceStore"]

_TTL_SECONDS = 90 * 86400  # 90 days
IST = timezone(timedelta(hours=5, minutes=30))


class PerformanceStore:
    """Persists performance snapshots to Redis with 90-day retention.

    Usage::

        store = PerformanceStore(redis_manager, db=2)
        await store.restore_tracker(tracker)   # on startup
        await store.save_daily(sid, snapshot)   # at EOD
        await store.save_all(tracker)           # at post-market
    """

    def __init__(self, redis_manager: RedisManager, db: int = 2) -> None:
        self._redis_manager = redis_manager
        self._db = db

    async def _redis(self):
        return await self._redis_manager.get(self._db)

    async def save_daily(self, strategy_id: str, snapshot: dict) -> None:
        """Save end-of-day snapshot. Key: perf:{strategy_id}:{date}."""
        try:
            r = await self._redis()
            date_str = datetime.now(IST).strftime("%Y-%m-%d")
            key = f"perf:{strategy_id}:{date_str}"
            await r.set(key, json.dumps(snapshot), ex=_TTL_SECONDS)
            logger.debug("Saved daily snapshot: %s", key)
        except Exception:
            logger.exception("Failed to save daily snapshot for %s", strategy_id)

    async def save_daily_returns(self, strategy_id: str, daily_returns: list[float]) -> None:
        """Persist the daily returns array for Sharpe continuity."""
        try:
            r = await self._redis()
            key = f"perf:{strategy_id}:daily_returns"
            await r.set(key, json.dumps(daily_returns), ex=_TTL_SECONDS)
        except Exception:
            logger.exception("Failed to save daily returns for %s", strategy_id)

    async def load_daily_returns(self, strategy_id: str) -> list[float]:
        """Load historical daily returns from Redis."""
        try:
            r = await self._redis()
            key = f"perf:{strategy_id}:daily_returns"
            raw = await r.get(key)
            if raw is None:
                return []
            data = json.loads(raw)
            return [float(x) for x in data]
        except Exception:
            logger.exception("Failed to load daily returns for %s", strategy_id)
            return []

    async def load_history(self, strategy_id: str, days: int = 90) -> list[dict]:
        """Load historical daily snapshots for a strategy."""
        results: list[dict] = []
        try:
            r = await self._redis()
            today = datetime.now(IST)
            for i in range(days):
                date = today - timedelta(days=i)
                key = f"perf:{strategy_id}:{date.strftime('%Y-%m-%d')}"
                raw = await r.get(key)
                if raw is not None:
                    data = json.loads(raw)
                    data["date"] = date.strftime("%Y-%m-%d")
                    results.append(data)
        except Exception:
            logger.exception("Failed to load history for %s", strategy_id)
        return results

    async def restore_tracker(self, tracker) -> None:
        """Restore daily_returns arrays from Redis on startup.

        Populates tracker._performances[sid].daily_returns from stored values.
        """
        from .performance_tracker import PerformanceTracker
        if not isinstance(tracker, PerformanceTracker):
            return

        restored = 0
        try:
            r = await self._redis()
            # Scan for all perf:*:daily_returns keys
            cursor = 0
            keys: list[str] = []
            while True:
                cursor, batch = await r.scan(cursor, match="perf:*:daily_returns", count=100)
                keys.extend(batch)
                if cursor == 0:
                    break

            for key in keys:
                # Extract strategy_id from key pattern: perf:{sid}:daily_returns
                if isinstance(key, bytes):
                    key = key.decode()
                parts = key.split(":")
                if len(parts) < 3:
                    continue
                sid = parts[1]

                raw = await r.get(key)
                if raw is None:
                    continue
                daily_returns = json.loads(raw)
                if not daily_returns:
                    continue

                perf = tracker._get_or_create(sid)
                perf.daily_returns.extend(daily_returns)
                restored += 1
                logger.info(
                    "Restored %d daily returns for %s (Sharpe continuity)",
                    len(daily_returns), sid,
                )
        except Exception:
            logger.exception("Performance restore failed — starting fresh")

        if restored > 0:
            logger.warning(
                "PERFORMANCE RECOVERY: restored daily returns for %d strategies",
                restored,
            )
        else:
            logger.info("Performance recovery: no historical data found")

    async def save_all(self, tracker) -> None:
        """Bulk save all strategy daily returns (called at post-market)."""
        from .performance_tracker import PerformanceTracker
        if not isinstance(tracker, PerformanceTracker):
            return

        saved = 0
        for sid, perf in tracker.get_all_performances().items():
            try:
                await self.save_daily_returns(sid, list(perf.daily_returns))
                await self.save_daily(sid, perf.to_dict())
                saved += 1
            except Exception:
                logger.exception("Failed to save performance for %s", sid)

        logger.info("Saved performance data for %d strategies", saved)

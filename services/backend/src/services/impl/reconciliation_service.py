"""Concrete ReconciliationReadService — backtest vs live alpha comparison."""
from __future__ import annotations

import logging
from typing import Any

from ..base import ReconciliationReadService, RedisReader

logger = logging.getLogger(__name__)


class ReconciliationReadServiceImpl(ReconciliationReadService):
    """Reads alpha reconciliation data from DB + Redis."""

    def __init__(
        self,
        db_pool: Any = None,
        redis_reader: RedisReader | None = None,
    ) -> None:
        self._pool = db_pool
        self._redis = redis_reader

    async def get_reconciliation(self, days: int = 30) -> dict[str, Any]:
        """Compare predicted vs actual returns over the last N days."""
        if self._pool is None:
            return {"entries": [], "overall_accuracy": 0.0, "period_days": days}
        try:
            rows = await self._pool.fetch(
                """
                SELECT date, accuracy, profit_factor, sharpe_estimate,
                       insights
                FROM ml_features.learning_log
                ORDER BY date DESC
                LIMIT $1
                """,
                days,
            )
            entries = [
                {
                    "date": str(r["date"]),
                    "accuracy": float(r["accuracy"]) if r.get("accuracy") else 0.0,
                    "profit_factor": float(r["profit_factor"]) if r.get("profit_factor") else 0.0,
                    "sharpe_estimate": float(r["sharpe_estimate"]) if r.get("sharpe_estimate") else 0.0,
                }
                for r in rows
            ]
            avg_accuracy = sum(e["accuracy"] for e in entries) / len(entries) if entries else 0.0
            return {
                "entries": entries,
                "overall_accuracy": round(avg_accuracy, 4),
                "period_days": days,
            }
        except Exception:
            logger.warning("get_reconciliation failed", exc_info=True)
            return {"entries": [], "overall_accuracy": 0.0, "period_days": days}

    async def get_backtest_comparison(self) -> dict[str, Any]:
        """Compare backtest Sharpe vs live Sharpe for recent period."""
        if self._redis is None:
            return {"backtest_sharpe": 0.0, "live_sharpe": 0.0, "gap": 0.0}
        try:
            import orjson
            raw = await self._redis.get(3, "alpha:backtest:comparison")
            if raw:
                return orjson.loads(raw)
        except Exception:
            logger.warning("get_backtest_comparison failed", exc_info=True)
        return {"backtest_sharpe": 0.0, "live_sharpe": 0.0, "gap": 0.0}

    async def get_alpha_decay(self, strategy_id: str | None = None) -> dict[str, Any]:
        """Measure alpha decay — how quickly signal profitability degrades over time."""
        if self._redis is None:
            return {"decay_half_life_min": 0, "decay_curve": []}
        try:
            import orjson
            key = f"alpha:decay:{strategy_id}" if strategy_id else "alpha:decay:global"
            raw = await self._redis.get(3, key)
            if raw:
                return orjson.loads(raw)
        except Exception:
            logger.warning("get_alpha_decay failed", exc_info=True)
        return {"decay_half_life_min": 0, "decay_curve": []}

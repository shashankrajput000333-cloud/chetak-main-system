"""Concrete AlphaReadService — universe rankings, layer attribution, pipeline status."""
from __future__ import annotations

import logging
from typing import Any

from ..base import AlphaReadService, RedisReader

logger = logging.getLogger(__name__)


class AlphaReadServiceImpl(AlphaReadService):
    """Reads alpha pyramid state from Redis + DB.

    Universe rankings come from the L1 model output stored in Redis DB 4.
    Layer attribution comes from the weekly verification task in Redis DB 3.
    """

    def __init__(
        self,
        db_pool: Any = None,
        redis_reader: RedisReader | None = None,
    ) -> None:
        self._pool = db_pool
        self._redis = redis_reader

    async def get_universe_rankings(self, limit: int = 20) -> list[dict[str, Any]]:
        """Get L1 universe model rankings (top N stocks by predicted return)."""
        if self._redis is None:
            return []
        try:
            import orjson
            raw = await self._redis.get(4, "alpha:universe:rankings")
            if raw:
                data = orjson.loads(raw)
                return data[:limit] if isinstance(data, list) else data.get("rankings", [])[:limit]
        except Exception:
            logger.warning("get_universe_rankings failed", exc_info=True)
        return []

    async def get_layer_attribution(self) -> dict[str, Any]:
        """Get per-layer Sharpe contribution from alpha verification."""
        if self._redis is None:
            return {"layers": [], "total_sharpe": 0.0}
        try:
            import orjson
            raw = await self._redis.get(3, "alpha:layer:attribution")
            if raw:
                return orjson.loads(raw)
        except Exception:
            logger.warning("get_layer_attribution failed", exc_info=True)
        return {"layers": [], "total_sharpe": 0.0}

    async def get_signal_pipeline_status(self) -> dict[str, Any]:
        """Get signal pipeline throughput and latency metrics."""
        if self._redis is None:
            return {"active_symbols": 0, "signals_today": 0, "avg_latency_ms": 0.0}
        try:
            import orjson
            raw = await self._redis.get(2, "alpha:pipeline:status")
            if raw:
                return orjson.loads(raw)
        except Exception:
            logger.warning("get_signal_pipeline_status failed", exc_info=True)
        return {"active_symbols": 0, "signals_today": 0, "avg_latency_ms": 0.0}

    async def get_model_comparison(self) -> list[dict[str, Any]]:
        """Get L1 vs L2 model performance comparison."""
        if self._pool is None:
            return []
        try:
            rows = await self._pool.fetch(
                """
                SELECT symbol, model_type, model_version, cv_log_loss,
                       feature_importance, created_at
                FROM ml_features.models
                ORDER BY created_at DESC
                LIMIT 50
                """,
            )
            return [
                {
                    "symbol": r["symbol"],
                    "model_type": r["model_type"],
                    "version": r["model_version"],
                    "cv_log_loss": float(r["cv_log_loss"]) if r.get("cv_log_loss") else None,
                    "created_at": str(r["created_at"]) if r.get("created_at") else "",
                }
                for r in rows
            ]
        except Exception:
            logger.warning("get_model_comparison failed", exc_info=True)
            return []

    async def get_sector_heatmap(self) -> dict[str, Any]:
        """Get sector-level alpha heatmap from universe rankings."""
        if self._redis is None:
            return {"sectors": [], "date": ""}
        try:
            import orjson
            raw = await self._redis.get(3, "alpha:sector:heatmap")
            if raw:
                return orjson.loads(raw)
        except Exception:
            logger.warning("get_sector_heatmap failed", exc_info=True)
        return {"sectors": [], "date": ""}

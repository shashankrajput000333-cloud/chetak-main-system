"""Concrete FeatureStoreReadService — feature freshness, coverage, importance."""
from __future__ import annotations

import logging
from typing import Any

from ..base import FeatureStoreReadService, RedisReader

logger = logging.getLogger(__name__)


class FeatureStoreReadServiceImpl(FeatureStoreReadService):
    """Reads feature store state from TimescaleDB + Redis."""

    def __init__(
        self,
        db_pool: Any = None,
        redis_reader: RedisReader | None = None,
    ) -> None:
        self._pool = db_pool
        self._redis = redis_reader

    async def get_feature_status(self) -> dict[str, Any]:
        """Feature store coverage: total vectors, symbols covered, latest timestamp."""
        if self._pool is None:
            return {"total_vectors": 0, "symbols_covered": 0, "latest": None, "version": ""}
        try:
            row = await self._pool.fetchrow(
                """
                SELECT
                    COUNT(*) AS total,
                    COUNT(DISTINCT symbol) AS symbols,
                    MAX(ts) AS latest,
                    MAX(model_version) AS version
                FROM ml_features.feature_vectors
                WHERE ts >= NOW() - INTERVAL '24 hours'
                """
            )
            return {
                "total_vectors": int(row["total"]) if row else 0,
                "symbols_covered": int(row["symbols"]) if row else 0,
                "latest": str(row["latest"]) if row and row["latest"] else None,
                "version": row["version"] if row and row["version"] else "",
            }
        except Exception:
            logger.warning("get_feature_status failed", exc_info=True)
            return {"total_vectors": 0, "symbols_covered": 0, "latest": None, "version": ""}

    async def get_feature_importance(self, model_version: str | None = None) -> list[dict[str, Any]]:
        """Get SHAP-based feature importance for the latest (or specified) model."""
        if self._pool is None:
            return []
        try:
            if model_version:
                row = await self._pool.fetchrow(
                    "SELECT feature_importance FROM ml_features.models WHERE model_version = $1",
                    model_version,
                )
            else:
                row = await self._pool.fetchrow(
                    "SELECT feature_importance FROM ml_features.models ORDER BY created_at DESC LIMIT 1",
                )
            if row and row.get("feature_importance"):
                import orjson
                data = row["feature_importance"]
                if isinstance(data, str):
                    data = orjson.loads(data)
                if isinstance(data, dict):
                    return [{"feature": k, "importance": v} for k, v in sorted(data.items(), key=lambda x: -abs(x[1]))]
                if isinstance(data, list):
                    return data
        except Exception:
            logger.warning("get_feature_importance failed", exc_info=True)
        return []

    async def get_feature_freshness(self) -> dict[str, Any]:
        """Per-symbol feature freshness — how recent is each symbol's latest vector."""
        if self._pool is None:
            return {"symbols": [], "stale_count": 0}
        try:
            rows = await self._pool.fetch(
                """
                SELECT symbol, MAX(ts) AS latest_ts
                FROM ml_features.feature_vectors
                GROUP BY symbol
                ORDER BY latest_ts DESC
                LIMIT 200
                """
            )
            from datetime import UTC, datetime
            now = datetime.now(UTC)
            symbols = []
            stale = 0
            for r in rows:
                latest = r["latest_ts"]
                age_min = (now - latest).total_seconds() / 60 if latest else 999
                is_stale = age_min > 10  # >10 min = stale
                if is_stale:
                    stale += 1
                symbols.append({
                    "symbol": r["symbol"],
                    "latest": str(latest) if latest else None,
                    "age_minutes": round(age_min, 1),
                    "stale": is_stale,
                })
            return {"symbols": symbols, "stale_count": stale}
        except Exception:
            logger.warning("get_feature_freshness failed", exc_info=True)
            return {"symbols": [], "stale_count": 0}

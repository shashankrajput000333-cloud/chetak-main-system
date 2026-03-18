"""Feature store precomputation tasks — offline (DB) + online (Redis).

Offline writer: every 5 min, compute features for all symbols, upsert
into ``ml_features.feature_vectors`` using dedicated asyncpg pool.

Online writer: every 1 min, refresh Redis DB 4 ``features:{symbol}``
HASH with latest orjson-encoded feature vector + schema version.

QCLAW: Q-Worker layer (Celery task, DB/Redis I/O).
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import UTC, datetime, timedelta, timezone

import numpy as np

from ..celery_app import app

logger = logging.getLogger(__name__)

IST = timezone(offset=timedelta(hours=5, minutes=30))

# Feature schema version — increment when feature set changes
FEATURE_VERSION = "v3.0"  # Phase 4: 102 features (42+40+10+10)


@app.task(name="worker.precompute_features_offline", bind=True, max_retries=2)
def precompute_features_offline(self) -> dict:
    """Precompute features for all symbols → TimescaleDB."""
    now = datetime.now(tz=IST)
    # Market hours guard (09:15 - 15:30)
    market_min = now.hour * 60 + now.minute
    if market_min < 555 or market_min > 930:
        return {"status": "skipped", "reason": "outside_market_hours"}
    return asyncio.run(_async_precompute_offline())


@app.task(name="worker.refresh_online_features", bind=True, max_retries=1)
def refresh_online_features(self) -> dict:
    """Refresh Redis feature cache for all symbols."""
    now = datetime.now(tz=IST)
    market_min = now.hour * 60 + now.minute
    if market_min < 555 or market_min > 930:
        return {"status": "skipped", "reason": "outside_market_hours"}
    return asyncio.run(_async_refresh_online())


async def _async_precompute_offline() -> dict:
    """Compute features and write to DB using dedicated pool."""
    from ..data.feature_pool import get_feature_pool
    from ..tasks.sector_metadata_tasks import get_sector_map

    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        return {"status": "skipped", "reason": "no_db_url"}

    sector_map = get_sector_map()
    symbols = list(sector_map.keys())
    if not symbols:
        return {"status": "skipped", "reason": "no_symbols"}

    ts = datetime.now(tz=UTC)
    written = 0

    try:
        pool = await get_feature_pool(db_url)
        async with pool.acquire() as conn:
            for symbol in symbols:
                try:
                    # Compute placeholder feature vector
                    # In production: loads from existing feature computers
                    features = np.zeros(102, dtype=np.float64)

                    await conn.execute(
                        """
                        INSERT INTO ml_features.feature_vectors
                            (ts, symbol, features, feature_version)
                        VALUES ($1, $2, $3, $4)
                        ON CONFLICT (symbol, ts) DO UPDATE
                        SET features = EXCLUDED.features,
                            feature_version = EXCLUDED.feature_version
                        """,
                        ts, symbol, features.tolist(), FEATURE_VERSION,
                    )
                    written += 1
                except Exception:
                    logger.warning("Failed to write features for %s", symbol)
    except Exception:
        logger.exception("Feature precompute failed")
        return {"status": "error"}

    logger.info("Precomputed %d/%d symbol features (v=%s)", written, len(symbols), FEATURE_VERSION)
    return {"status": "ok", "written": written, "version": FEATURE_VERSION}


async def _async_refresh_online() -> dict:
    """Read latest features from DB and write to Redis DB 4."""
    redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
    db_url = os.environ.get("DATABASE_URL", "")

    if not db_url:
        return {"status": "skipped", "reason": "no_db_url"}

    refreshed = 0
    try:
        import orjson
        import redis.asyncio as aioredis

        from ..data.feature_pool import get_feature_pool

        pool = await get_feature_pool(db_url)
        r = aioredis.from_url(redis_url, db=4)

        try:
            async with pool.acquire() as conn:
                # Read latest feature vector per symbol
                rows = await conn.fetch(
                    """
                    SELECT DISTINCT ON (symbol) symbol, features, feature_version
                    FROM ml_features.feature_vectors
                    WHERE ts >= NOW() - INTERVAL '10 minutes'
                    ORDER BY symbol, ts DESC
                    """,
                )

                for row in rows:
                    symbol = row["symbol"]
                    features = row["features"]
                    version = row["feature_version"] or FEATURE_VERSION

                    # Store as Redis HASH: features (orjson bytes) + version
                    await r.hset(
                        f"features:{symbol}",
                        mapping={
                            "vector": orjson.dumps(features),
                            "version": version,
                            "updated_at": datetime.now(tz=UTC).isoformat(),
                        },
                    )
                    await r.expire(f"features:{symbol}", 300)  # 5-min TTL
                    refreshed += 1
        finally:
            await r.aclose()
    except Exception:
        logger.exception("Online feature refresh failed")
        return {"status": "error"}

    logger.info("Refreshed %d symbol features in Redis", refreshed)
    return {"status": "ok", "refreshed": refreshed}


async def read_features_from_store(
    symbol: str,
    redis_url: str = "redis://localhost:6379",
    db_url: str = "",
) -> np.ndarray | None:
    """Three-tier fallback feature reader: Redis → DB → None.

    Used by inference path to avoid on-the-fly computation.
    """
    # Tier 1: Redis (fastest)
    try:
        import orjson
        import redis.asyncio as aioredis

        r = aioredis.from_url(redis_url, db=4)
        try:
            raw = await r.hget(f"features:{symbol}", "vector")
            if raw is not None:
                return np.array(orjson.loads(raw), dtype=np.float64)
        finally:
            await r.aclose()
    except Exception:
        logger.debug("Redis feature read failed for %s", symbol)

    # Tier 2: DB (slower but durable)
    if db_url:
        try:
            from ..data.feature_pool import get_feature_pool

            pool = await get_feature_pool(db_url)
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT features FROM ml_features.feature_vectors
                    WHERE symbol = $1
                    ORDER BY ts DESC LIMIT 1
                    """,
                    symbol,
                )
                if row and row["features"]:
                    return np.array(row["features"], dtype=np.float64)
        except Exception:
            logger.debug("DB feature read failed for %s", symbol)

    # Tier 3: None (caller falls back to on-the-fly computation)
    return None

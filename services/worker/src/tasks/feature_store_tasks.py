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
from datetime import UTC, datetime

import numpy as np

from chetak_config_common.clock import IST

from ..celery_app import app
from ..config import WorkerConfig
from ..db import strip_redis_db

logger = logging.getLogger(__name__)

# Feature schema version — increment when feature set changes
FEATURE_VERSION = "v4.0"  # L2=82 (base 42 + multi_tf 40), L1=108 (all features)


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

    db_url = WorkerConfig().database_url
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
                    # Compute L2 feature vector (82-dim: 42 base + 40 multi-TF)
                    features = await _compute_l2_features(conn, symbol)
                    if features is None:
                        continue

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


async def _compute_l2_features(conn: object, symbol: str) -> np.ndarray | None:
    """Compute L2 feature vector (82-dim) for one symbol from DB data.

    Loads recent 1m OHLCV + higher-TF candles, computes base (42) +
    multi-TF (40) features. Returns None if insufficient data.
    """
    import pandas as pd

    # Load last 200 1m candles
    rows = await conn.fetch(
        """
        SELECT ts AS timestamp, o AS open, h AS high, l AS low, c AS close, v AS volume
        FROM market_data.ohlcv_1m
        WHERE symbol = $1 AND ts >= NOW() - INTERVAL '4 hours'
        ORDER BY ts ASC
        LIMIT 200
        """,
        symbol,
    )
    if len(rows) < 60:  # Need at least 60 candles for meaningful indicators
        return None

    df = pd.DataFrame([dict(r) for r in rows])
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Base 42 features
    try:
        from ..ml.enhanced_features import EnhancedFeatureEngineer
        engineer = EnhancedFeatureEngineer()
        features_df = engineer.compute(df)
        if features_df.empty:
            return None
        base_features = features_df.iloc[-1].values.astype(np.float64)
    except Exception:
        logger.debug("Base feature computation failed for %s", symbol)
        return None

    # Multi-TF 40 features (use compute() snapshot, not compute_aligned)
    try:
        from ..ml.multi_tf_features import MultiTFFeatureComputer
        multi_tf = MultiTFFeatureComputer()

        # Load higher-TF data
        tf_tables = {"5m": "ohlcv_5m", "15m": "ohlcv_15m", "1h": "ohlcv_1h", "daily": "ohlcv_daily"}
        tf_dfs = {}
        for tf, table in tf_tables.items():
            tf_rows = await conn.fetch(
                f"""
                SELECT ts AS timestamp, o AS open, h AS high, l AS low, c AS close, v AS volume
                FROM market_data.{table}
                WHERE symbol = $1 AND ts >= NOW() - INTERVAL '30 days'
                ORDER BY ts DESC LIMIT 50
                """,
                symbol,
            )
            if tf_rows:
                tf_df = pd.DataFrame([dict(r) for r in reversed(tf_rows)])
                for col in ("open", "high", "low", "close", "volume"):
                    tf_df[col] = pd.to_numeric(tf_df[col], errors="coerce")
                tf_dfs[tf] = tf_df

        multi_tf_features = multi_tf.compute(
            ohlcv_5m=tf_dfs.get("5m"),
            ohlcv_15m=tf_dfs.get("15m"),
            ohlcv_1h=tf_dfs.get("1h"),
            ohlcv_daily=tf_dfs.get("daily"),
        )
    except Exception:
        logger.debug("Multi-TF feature computation failed for %s", symbol)
        multi_tf_features = np.full(40, np.nan, dtype=np.float64)

    # Concatenate: base(42) + multi_tf(40) = 82
    features = np.concatenate([base_features, multi_tf_features])
    features = np.nan_to_num(features, nan=0.0, posinf=0.0, neginf=0.0)
    return features


async def _async_refresh_online() -> dict:
    """Read latest features from DB and write to Redis DB 4."""
    _config = WorkerConfig()
    redis_url = _config.redis_url
    db_url = _config.database_url

    if not db_url:
        return {"status": "skipped", "reason": "no_db_url"}

    refreshed = 0
    try:
        import orjson
        import redis.asyncio as aioredis

        from ..data.feature_pool import get_feature_pool

        pool = await get_feature_pool(db_url)
        r = aioredis.from_url(strip_redis_db(redis_url), db=4)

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
    redis_url: str = "",
    db_url: str = "",
) -> np.ndarray | None:
    """Three-tier fallback feature reader: Redis → DB → None.

    Used by inference path to avoid on-the-fly computation.
    """
    if not redis_url:
        redis_url = WorkerConfig().redis_url
    # Tier 1: Redis (fastest)
    try:
        import orjson
        import redis.asyncio as aioredis

        r = aioredis.from_url(strip_redis_db(redis_url), db=4)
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

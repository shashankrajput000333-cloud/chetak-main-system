"""Maintenance tasks -- TimescaleDB compression, retention, health checks.

Runs periodically to:
- Trigger chunk compression on hypertables (reduces storage 90%+)
- Execute retention policies (drop expired chunks)
- Verify connectivity to all infrastructure dependencies
"""
from __future__ import annotations

import logging

import asyncpg

from chetak_infra_common import KafkaProducerManager, RedisManager

from ..celery_app import app
from ..config import WorkerConfig
from ..db import create_worker_pool

logger = logging.getLogger(__name__)


def _get_config() -> WorkerConfig:
    return WorkerConfig()


async def _async_trigger_compression() -> dict:
    """Trigger TimescaleDB compression on eligible chunks."""
    config = _get_config()
    chunks_compressed = 0

    pool = await create_worker_pool(config)
    try:
        async with pool.acquire() as conn:
            # Get list of chunks eligible for compression
            # (older than compression_after setting, typically 1 hour)
            rows = await conn.fetch(
                """
                SELECT chunk_schema || '.' || chunk_name AS chunk_id
                FROM timescaledb_information.chunks
                WHERE is_compressed = false
                  AND range_end < NOW() - INTERVAL '1 hour'
                ORDER BY range_end ASC
                LIMIT 50
                """
            )
            for row in rows:
                chunk_id = row["chunk_id"]
                try:
                    await conn.execute("SELECT compress_chunk($1::regclass)", chunk_id)
                    chunks_compressed += 1
                except Exception:
                    logger.warning("Failed to compress chunk: %s", chunk_id)

            logger.info("Compression: %d chunks compressed", chunks_compressed)
    except Exception:
        logger.exception("Compression task error")
    finally:
        await pool.close()

    return {"status": "completed", "chunks_compressed": chunks_compressed}


async def _async_retention_cleanup() -> dict:
    """Run retention policies -- drop chunks beyond retention window."""
    config = _get_config()
    chunks_dropped = 0

    pool = await create_worker_pool(config)
    try:
        async with pool.acquire() as conn:
            # Historical ticks: retain 30 days (raw ticks are large)
            result = await conn.fetchval(
                "SELECT drop_chunks('market_data.historical_ticks', older_than => INTERVAL '30 days')"
            )
            if result:
                chunks_dropped += result

            # OHLCV 1m candles: retain 1 year
            result = await conn.fetchval(
                "SELECT drop_chunks('market_data.ohlcv_1m', older_than => INTERVAL '365 days')"
            )
            if result:
                chunks_dropped += result

            logger.info("Retention cleanup: %d chunks dropped", chunks_dropped)
    except Exception:
        logger.exception("Retention cleanup error")
    finally:
        await pool.close()

    return {"status": "completed", "chunks_dropped": chunks_dropped}


async def _async_health_check() -> dict:
    """Ping all infrastructure dependencies."""
    config = _get_config()
    checks = {"redis": False, "postgres": False, "kafka": False}

    # Redis
    try:
        redis_mgr = RedisManager(base_url=config.redis_url)
        r = await redis_mgr.get(0)
        await r.ping()
        checks["redis"] = True
        await redis_mgr.close_all()
    except Exception:
        logger.warning("Health check: Redis unreachable")

    # PostgreSQL
    try:
        dsn = config.database_url.replace("postgresql+asyncpg://", "postgresql://")
        conn = await asyncpg.connect(dsn)
        await conn.execute("SELECT 1")
        checks["postgres"] = True
        await conn.close()
    except Exception:
        logger.warning("Health check: PostgreSQL unreachable")

    # Kafka
    try:
        kafka_mgr = KafkaProducerManager(bootstrap_servers=config.kafka_bootstrap)
        await kafka_mgr.start()
        checks["kafka"] = True
        await kafka_mgr.stop()
    except Exception:
        logger.warning("Health check: Kafka unreachable")

    all_ok = all(checks.values())
    if all_ok:
        logger.info("Health check: all dependencies OK")
    else:
        failed = [k for k, v in checks.items() if not v]
        logger.error("Health check FAILED: %s", failed)

    return {"status": "completed" if all_ok else "degraded", "checks": checks}


@app.task(
    name="worker.trigger_compression",
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    max_retries=2,
    retry_backoff=True,
    retry_backoff_max=120,
)
def trigger_compression() -> dict:
    """Trigger TimescaleDB compression on eligible chunks."""
    import asyncio

    logger.info("Triggering TimescaleDB compression...")
    return asyncio.run(_async_trigger_compression())


@app.task(
    name="worker.retention_cleanup",
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    max_retries=2,
    retry_backoff=True,
    retry_backoff_max=120,
)
def retention_cleanup() -> dict:
    """Run retention policy cleanup."""
    import asyncio

    logger.info("Running retention cleanup...")
    return asyncio.run(_async_retention_cleanup())


@app.task(name="worker.health_check")
def health_check() -> dict:
    """Periodic health check of worker dependencies."""
    import asyncio

    return asyncio.run(_async_health_check())

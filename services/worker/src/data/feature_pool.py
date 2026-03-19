"""Dedicated asyncpg pool for feature store precomputation.

Separate from Celery task DB connections to prevent connection starvation.
Max 3 connections — feature queries are batch reads, not latency-sensitive.

QCLAW: Q-Adapter layer (DB access).
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_pool: object | None = None


async def get_feature_pool(db_url: str, max_size: int = 3) -> object:
    """Get or create the feature-dedicated connection pool.

    Lazy singleton — created on first call, reused thereafter.
    """
    import asyncpg

    global _pool
    if _pool is None or getattr(_pool, "_closed", True):
        _pool = await asyncpg.create_pool(
            db_url,
            min_size=1,
            max_size=max_size,
            command_timeout=30,
            statement_cache_size=0,  # Avoid stale plans
        )
        logger.info("Feature pool created (max_size=%d)", max_size)
    return _pool


async def close_feature_pool() -> None:
    """Shutdown hook — call from Celery worker_shutdown signal."""
    global _pool
    if _pool is not None and not getattr(_pool, "_closed", True):
        await _pool.close()
        _pool = None
        logger.info("Feature pool closed")

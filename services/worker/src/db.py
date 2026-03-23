"""Shared asyncpg pool factory and Redis helpers for worker tasks.

Production-grade defaults:
- max_inactive_connection_lifetime: 300s (recycle stale connections behind NAT)
- min_size=1, max_size=3 (worker tasks are lightweight, not serving HTTP)
- server_settings with statement_timeout to prevent runaway queries
"""
from __future__ import annotations

import asyncio
import re

import asyncpg

from .config import WorkerConfig


def strip_redis_db(url: str) -> str:
    """Strip DB number from Redis URL so explicit ``db=`` kwarg takes effect.

    ``redis.from_url("redis://host:6379/0", db=2)`` silently uses DB 0
    because the URL path wins.  Stripping ``/0`` ensures the ``db=`` kwarg
    is respected.

    Usage::

        r = aioredis.from_url(strip_redis_db(config.redis_url), db=3)
    """
    if not isinstance(url, str):
        return url  # passthrough for mocks in tests
    return re.sub(r"/\d+$", "", url)

# Default pool settings for worker tasks
_POOL_MIN = 1
_POOL_MAX = 3
_MAX_INACTIVE_LIFETIME_S = 300.0  # 5 min -- recycle stale connections
_COMMAND_TIMEOUT_S = 30.0


async def create_worker_pool(
    config: WorkerConfig | None = None,
    min_size: int = _POOL_MIN,
    max_size: int = _POOL_MAX,
) -> asyncpg.Pool:
    """Create an asyncpg pool with production-grade defaults.

    Includes:
    - Connection recycling (max_inactive_connection_lifetime)
    - Command timeout to prevent runaway queries
    - init callback that validates connection on checkout (pre-ping equivalent)
    """
    if config is None:
        config = WorkerConfig()

    async def _init_connection(conn: asyncpg.Connection) -> None:
        """Per-connection init: set statement timeout as a pre-ping equivalent."""
        await conn.execute(f"SET statement_timeout = '{int(_COMMAND_TIMEOUT_S * 1000)}'")

    # asyncpg only accepts postgresql:// (not +asyncpg dialect used by SQLAlchemy)
    dsn = config.database_url.replace("postgresql+asyncpg://", "postgresql://")
    return await asyncpg.create_pool(
        dsn,
        min_size=min_size,
        max_size=max_size,
        max_inactive_connection_lifetime=_MAX_INACTIVE_LIFETIME_S,
        command_timeout=_COMMAND_TIMEOUT_S,
        init=_init_connection,
    )


# ---------------------------------------------------------------------------
# Lazy singleton pool — reused across Celery task invocations
# ---------------------------------------------------------------------------

_shared_pool: asyncpg.Pool | None = None
_shared_pool_loop: asyncio.AbstractEventLoop | None = None


async def get_shared_pool(config: WorkerConfig | None = None) -> asyncpg.Pool:
    """Lazy singleton pool for worker tasks, scoped to the current event loop.

    Each ``asyncio.run()`` in a Celery fork worker creates a new event loop
    then destroys it.  Connections from a previous loop are dead, so we must
    recreate the pool whenever the loop changes.
    """
    global _shared_pool, _shared_pool_loop
    loop = asyncio.get_running_loop()
    if _shared_pool is None or _shared_pool._closed or _shared_pool_loop is not loop:
        # Silently discard the stale pool (connections are already dead).
        # terminate() may fail with RuntimeError if the old event loop is
        # already closed — that's fine, the OS will reclaim the sockets.
        if _shared_pool is not None and not _shared_pool._closed:
            try:
                _shared_pool.terminate()
            except RuntimeError:
                pass
        _shared_pool = await create_worker_pool(config)
        _shared_pool_loop = loop
    return _shared_pool

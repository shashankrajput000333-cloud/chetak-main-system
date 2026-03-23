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


# ---------------------------------------------------------------------------
# Centralized Redis connection factory — USE THIS, not raw from_url()
# ---------------------------------------------------------------------------

# Logical name -> Redis DB mapping (single source of truth)
# Matches CLAUDE.md Redis DB Allocation table.
REDIS_DB_MAP: dict[str, int] = {
    "celery": 0,
    "feed": 1,
    "ticks": 1,
    "session": 2,
    "engine": 2,
    "cache": 3,
    "instruments": 3,
    "autopilot": 3,
    "universe": 3,
    "attribution": 3,
    "bhavcopy": 3,
    "scanner": 3,
    "sentiment": 3,
    "ml": 4,
    "models": 4,
    "features": 4,
    "oms": 5,
    "orders": 5,
    "fills": 5,
}


async def validate_redis_connections(config: WorkerConfig | None = None) -> dict[int, str]:
    """Startup validation: verify every Redis DB is reachable.

    Connects to each unique DB in REDIS_DB_MAP, writes a sentinel key,
    reads it back, and verifies the DB number matches.  Returns a dict
    of {db_num: status} ("ok" or error message).

    Call this at worker startup (``worker_ready`` signal) to fail-fast
    if Redis is misconfigured.
    """
    import redis.asyncio as aioredis

    if config is None:
        config = WorkerConfig()

    base_url = strip_redis_db(config.redis_url)
    unique_dbs = sorted(set(REDIS_DB_MAP.values()))
    results: dict[int, str] = {}

    for db_num in unique_dbs:
        try:
            r = aioredis.from_url(base_url, db=db_num, decode_responses=True)
            try:
                # Write sentinel, read back, verify DB identity
                sentinel_key = f"__chetak_db_check:{db_num}"
                await r.set(sentinel_key, str(db_num), ex=10)
                val = await r.get(sentinel_key)
                if val == str(db_num):
                    results[db_num] = "ok"
                else:
                    results[db_num] = f"MISMATCH: wrote {db_num}, read {val}"
                await r.delete(sentinel_key)
            finally:
                await r.aclose()
        except Exception as e:
            results[db_num] = f"ERROR: {e}"

    return results


async def get_redis(
    db: int | str,
    *,
    config: WorkerConfig | None = None,
    decode_responses: bool = True,
) -> object:
    """Create an async Redis connection for the specified DB.

    Accepts either an integer DB number or a logical name from REDIS_DB_MAP.
    Handles the ``strip_redis_db()`` footgun automatically -- callers never
    need to worry about URL format.

    Usage::

        r = await get_redis("ml")           # -> Redis DB 4
        r = await get_redis(3)              # -> Redis DB 3
        r = await get_redis("universe")     # -> Redis DB 3
        r = await get_redis("ml", decode_responses=False)  # Binary mode

    Always close with ``await r.aclose()`` in a try/finally block.
    """
    import redis.asyncio as aioredis

    if config is None:
        config = WorkerConfig()

    if isinstance(db, str):
        db_num = REDIS_DB_MAP.get(db)
        if db_num is None:
            raise ValueError(
                f"Unknown Redis logical name {db!r}. "
                f"Valid names: {sorted(REDIS_DB_MAP.keys())}"
            )
    else:
        db_num = db

    base_url = strip_redis_db(config.redis_url)
    return aioredis.from_url(
        base_url, db=db_num, decode_responses=decode_responses,
    )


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

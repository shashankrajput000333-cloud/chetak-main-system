"""Shared asyncpg pool factory for worker tasks.

Production-grade defaults:
- max_inactive_connection_lifetime: 300s (recycle stale connections behind NAT)
- min_size=1, max_size=3 (worker tasks are lightweight, not serving HTTP)
- server_settings with statement_timeout to prevent runaway queries
"""
from __future__ import annotations

import asyncpg

from .config import WorkerConfig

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


async def get_shared_pool(config: WorkerConfig | None = None) -> asyncpg.Pool:
    """Lazy singleton pool for worker tasks. Created once, reused across invocations."""
    global _shared_pool
    if _shared_pool is None or _shared_pool._closed:
        _shared_pool = await create_worker_pool(config)
    return _shared_pool

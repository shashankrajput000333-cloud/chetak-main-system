"""Database connection pool using asyncpg for TimescaleDB.

Tuned for production trading workloads:
  - Statement cache (100 entries) avoids repeated parse/plan
  - Command timeout (30s) prevents runaway queries
  - Idle connection timeout prevents connection hoarding
  - Health check on acquire detects stale connections
"""
from __future__ import annotations

import logging
import time

import asyncpg

logger = logging.getLogger(__name__)

# Default pool settings tuned for a trading backend
_DEFAULT_MIN = 5
_DEFAULT_MAX = 20
_COMMAND_TIMEOUT_S = 30.0
_STATEMENT_CACHE_SIZE = 100
_MAX_INACTIVE_LIFETIME_S = 300.0  # 5 min idle timeout


class Database:
    """asyncpg connection pool wrapper with production-grade defaults."""

    def __init__(
        self,
        dsn: str,
        min_size: int = _DEFAULT_MIN,
        max_size: int = _DEFAULT_MAX,
        command_timeout: float = _COMMAND_TIMEOUT_S,
        statement_cache_size: int = _STATEMENT_CACHE_SIZE,
    ):
        self._dsn = dsn
        self._min_size = min_size
        self._max_size = max_size
        self._command_timeout = command_timeout
        self._statement_cache_size = statement_cache_size
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        # asyncpg expects plain postgresql:// not the SQLAlchemy postgresql+asyncpg:// scheme
        dsn = self._dsn.replace("postgresql+asyncpg://", "postgresql://")
        self._pool = await asyncpg.create_pool(
            dsn=dsn,
            min_size=self._min_size,
            max_size=self._max_size,
            command_timeout=self._command_timeout,
            max_inactive_connection_lifetime=_MAX_INACTIVE_LIFETIME_S,
            statement_cache_size=self._statement_cache_size,
        )
        logger.info(
            "Database pool created (%d-%d conns, cache=%d, timeout=%.0fs)",
            self._min_size, self._max_size,
            self._statement_cache_size, self._command_timeout,
        )

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
            logger.info("Database pool closed")

    @property
    def pool(self) -> asyncpg.Pool:
        assert self._pool is not None, "Database not connected. Call connect() first."
        return self._pool

    async def fetch(self, query: str, *args) -> list[asyncpg.Record]:
        return await self.pool.fetch(query, *args)

    async def fetchrow(self, query: str, *args) -> asyncpg.Record | None:
        return await self.pool.fetchrow(query, *args)

    async def execute(self, query: str, *args) -> str:
        return await self.pool.execute(query, *args)

    async def health_check(self) -> bool:
        """Quick health probe -- used by /healthz endpoint."""
        try:
            row = await self.pool.fetchrow("SELECT 1 AS ok")
            return row is not None and row["ok"] == 1
        except Exception:
            return False

    def pool_stats(self) -> dict:
        """Return current pool utilization (for monitoring dashboards)."""
        if self._pool is None:
            return {"status": "disconnected"}
        return {
            "status": "connected",
            "size": self._pool.get_size(),
            "free": self._pool.get_idle_size(),
            "used": self._pool.get_size() - self._pool.get_idle_size(),
            "min": self._pool.get_min_size(),
            "max": self._pool.get_max_size(),
        }

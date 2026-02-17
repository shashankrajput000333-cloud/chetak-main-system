"""Alembic migrations environment -- async engine configuration.

Supports both offline (SQL script generation) and online (live DB) modes.
Uses the same DATABASE_URL as the backend service via BackendConfig.
"""
from __future__ import annotations

import asyncio
import logging

from alembic import context
from sqlalchemy import pool, text
from sqlalchemy.ext.asyncio import create_async_engine

logger = logging.getLogger("alembic.env")

# No SQLAlchemy ORM metadata -- raw SQL migrations only
target_metadata = None


def _get_database_url() -> str:
    """Resolve database URL from BackendConfig, converting to async driver."""
    try:
        from src.core.config import BackendConfig
        config = BackendConfig()
        url = config.database_url
    except Exception:
        import os
        url = os.environ.get(
            "BACKEND_DATABASE_URL",
            "postgresql+asyncpg://chetak:change-me-local@timescaledb:5432/trading_db",
        )

    # Convert postgresql:// to postgresql+asyncpg:// for async driver
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode -- generates SQL script without DB connection."""
    url = _get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    """Execute migrations within a synchronous connection context."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create async engine and run migrations."""
    url = _get_database_url()
    connectable = create_async_engine(
        url,
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode -- connects to actual database."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

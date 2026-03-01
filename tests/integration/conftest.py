"""Shared fixtures for integration tests against real Docker services.

Lifecycle:
  session-start  -> create asyncpg pool, apply full schema (all 9 migrations)
  each test      -> run inside a transaction that is ROLLED BACK (zero side-effects)
  session-end    -> DROP SCHEMA public CASCADE (clean slate), close pool

Pre-requisites:
  docker compose -f infrastructure/docker/docker-compose.test.yml up -d
  Wait for healthcheck to pass (~5 seconds).

Environment overrides:
  TEST_DATABASE_URL    (default: postgresql://chetak_test:chetak_test_pw@localhost:15432/chetak_test)
  TEST_REDIS_URL       (default: redis://localhost:16379/15)
  TEST_KAFKA_BOOTSTRAP (default: localhost:19092)

Usage:
  pytest tests/integration/ -v -m integration
"""
from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from pathlib import Path

import asyncpg
import pytest
import pytest_asyncio

# ---------------------------------------------------------------------------
# Connection defaults (match docker-compose.test.yml)
# ---------------------------------------------------------------------------
_DEFAULT_DSN = "postgresql://chetak_test:chetak_test_pw@localhost:15432/chetak_test"

# ---------------------------------------------------------------------------
# Schema SQL -- collected from alembic/versions/ 001..009
# ---------------------------------------------------------------------------
_MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "alembic" / "versions"

# Ordered list matching the revision chain.
# NOTE: 010 is skipped because it ALTERs tables in the `market_data` schema
# which is not created by any migration (created at runtime by data ingestion).
_MIGRATION_FILES = [
    "001_add_audit_log_table.py",
    "002_add_trade_log_and_reporting.py",
    "003_add_result_tables.py",
    "004_add_fills_table.py",
    "005_audit_log_immutable.py",
    "006_add_orders_table.py",
    "007_add_strategies_table.py",
    "008_add_users_table.py",
    "009_add_indexes_and_constraints.py",
    # 010_extend_historical_data.py -- skipped (requires market_data schema)
    "011_add_projection_tables.py",
]


def _extract_upgrade_sql(migration_path: Path) -> str:
    """Parse an Alembic migration file and extract the upgrade SQL.

    Supports two migration formats:
    1. Old-style: ``def upgrade(): op.execute(\"\"\"SQL\"\"\")``
       SQL is extracted from triple-quoted strings inside the function body.
    2. New-style: ``UPGRADE_SQL = \"\"\"SQL\"\"\"; def upgrade(conn): conn.execute(UPGRADE_SQL)``
       SQL is extracted from the module-level ``UPGRADE_SQL`` constant.
    """
    source = migration_path.read_text(encoding="utf-8")

    # Try new-style first: look for module-level UPGRADE_SQL constant
    upgrade_sql_idx = source.find("UPGRADE_SQL")
    if upgrade_sql_idx != -1:
        # Extract the triple-quoted string value
        for delim in ['"""', "'''"]:
            start = source.find(delim, upgrade_sql_idx)
            if start == -1:
                continue
            end = source.find(delim, start + 3)
            if end == -1:
                continue
            return source[start + 3 : end].strip()

    # Fall back to old-style: extract SQL from upgrade() function body
    idx = source.find("def upgrade()")
    if idx == -1:
        return ""
    body = source[idx:]

    # Find the next def (downgrade) to bound the search
    next_def = body.find("\ndef downgrade()")
    if next_def > 0:
        body = body[:next_def]

    # Extract all triple-quoted strings (the SQL blocks)
    sql_blocks: list[str] = []
    for delim in ['"""', "'''"]:
        pos = 0
        while True:
            start = body.find(delim, pos)
            if start == -1:
                break
            end = body.find(delim, start + 3)
            if end == -1:
                break
            sql_blocks.append(body[start + 3 : end].strip())
            pos = end + 3

    return "\n".join(sql_blocks)


async def _apply_schema(pool: asyncpg.Pool) -> None:
    """Apply all migrations to a freshly-created test database."""
    async with pool.acquire() as conn:
        for filename in _MIGRATION_FILES:
            path = _MIGRATIONS_DIR / filename
            if not path.exists():
                raise FileNotFoundError(f"Migration file not found: {path}")
            sql = _extract_upgrade_sql(path)
            if sql.strip():
                await conn.execute(sql)


async def _teardown_schema(pool: asyncpg.Pool) -> None:
    """Drop everything so the next session starts clean."""
    async with pool.acquire() as conn:
        await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")


# ---------------------------------------------------------------------------
# Session-scoped fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def db_dsn() -> str:
    return os.getenv("TEST_DATABASE_URL", _DEFAULT_DSN)


@pytest.fixture(scope="session")
def redis_url() -> str:
    return os.getenv("TEST_REDIS_URL", "redis://localhost:16379/15")


@pytest.fixture(scope="session")
def kafka_bootstrap() -> str:
    return os.getenv("TEST_KAFKA_BOOTSTRAP", "localhost:19092")


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def db_pool(db_dsn: str) -> AsyncGenerator[asyncpg.Pool, None]:
    """Create a session-scoped asyncpg pool and apply the full schema.

    After all tests complete, the schema is torn down.
    """
    pool = await asyncpg.create_pool(
        dsn=db_dsn,
        min_size=2,
        max_size=5,
        command_timeout=15.0,
    )
    try:
        await _apply_schema(pool)
        yield pool
    finally:
        await _teardown_schema(pool)
        await pool.close()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def redis_client(redis_url: str):
    """Session-scoped Redis client for integration tests."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        pytest.skip("redis[asyncio] not installed")
        return

    client = aioredis.from_url(redis_url, decode_responses=True)
    try:
        await client.ping()
    except Exception:
        pytest.skip("Redis test server not available (run docker-compose.test.yml)")
        return
    try:
        yield client
    finally:
        await client.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def clean_redis(redis_client):
    """Per-test fixture that flushes the test Redis DB before each test."""
    await redis_client.flushdb()
    return redis_client


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def kafka_producer(kafka_bootstrap: str):
    """Session-scoped Kafka producer for integration tests."""
    try:
        from aiokafka import AIOKafkaProducer
    except ImportError:
        pytest.skip("aiokafka not installed")
        return

    producer = AIOKafkaProducer(
        bootstrap_servers=kafka_bootstrap,
        value_serializer=lambda v: __import__("orjson").dumps(v),
    )
    try:
        await producer.start()
    except Exception:
        pytest.skip("Kafka test server not available (run docker-compose.test.yml)")
        return
    try:
        yield producer
    finally:
        await producer.stop()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def kafka_consumer_factory(kafka_bootstrap: str):
    """Factory fixture to create short-lived Kafka consumers for test assertions."""
    consumers = []

    async def _create(topic: str, group_id: str = "test-group"):
        try:
            from aiokafka import AIOKafkaConsumer
        except ImportError:
            pytest.skip("aiokafka not installed")

        consumer = AIOKafkaConsumer(
            topic,
            bootstrap_servers=kafka_bootstrap,
            group_id=group_id,
            auto_offset_reset="earliest",
            value_deserializer=lambda v: __import__("orjson").loads(v),
            consumer_timeout_ms=5000,
        )
        await consumer.start()
        consumers.append(consumer)
        return consumer

    yield _create

    for c in consumers:
        await c.stop()


# ---------------------------------------------------------------------------
# Per-test fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(loop_scope="session")
async def conn(db_pool: asyncpg.Pool) -> AsyncGenerator[asyncpg.Connection, None]:
    """Provide a connection wrapped in a transaction that is always rolled back.

    This ensures each test starts from a clean state without needing to
    truncate tables or re-apply migrations.
    """
    async with db_pool.acquire() as connection:
        tx = connection.transaction()
        await tx.start()
        try:
            yield connection
        finally:
            await tx.rollback()


@pytest.fixture()
def order_repo(conn: asyncpg.Connection):
    """PgOrderRepository backed by the test connection (in a rolled-back tx)."""
    # We wrap the connection in a minimal pool-like object so the repo
    # methods that call self._pool.fetch / execute / fetchrow work.
    from services.backend.src.repositories.postgres import PgOrderRepository
    return PgOrderRepository(_SingleConnPool(conn))


@pytest.fixture()
def strategy_repo(conn: asyncpg.Connection):
    from services.backend.src.repositories.postgres import PgStrategyRepository
    return PgStrategyRepository(_SingleConnPool(conn))


@pytest.fixture()
def user_repo(conn: asyncpg.Connection):
    from services.backend.src.repositories.postgres import PgUserRepository
    return PgUserRepository(_SingleConnPool(conn))


@pytest.fixture()
def fill_repo(conn: asyncpg.Connection):
    from services.backend.src.repositories.postgres import PgFillRepository
    return PgFillRepository(_SingleConnPool(conn))


@pytest.fixture()
def trade_log_repo(conn: asyncpg.Connection):
    from services.backend.src.repositories.postgres import PgTradeLogRepository
    return PgTradeLogRepository(_SingleConnPool(conn))


@pytest.fixture()
def margin_snapshot_repo(conn: asyncpg.Connection):
    from services.backend.src.repositories.postgres import PgMarginSnapshotRepository
    return PgMarginSnapshotRepository(_SingleConnPool(conn))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _SingleConnPool:
    """Thin wrapper that makes a single asyncpg.Connection quack like a Pool.

    The Pg*Repository classes call ``self._pool.fetch()``, ``self._pool.execute()``,
    ``self._pool.fetchrow()``, and ``self._pool.fetchval()``.  This adapter
    delegates those to the underlying connection so the repository code
    works unchanged inside the rolled-back test transaction.
    """

    def __init__(self, conn: asyncpg.Connection) -> None:
        self._conn = conn

    async def fetch(self, query: str, *args, **kwargs):
        return await self._conn.fetch(query, *args, **kwargs)

    async def fetchrow(self, query: str, *args, **kwargs):
        return await self._conn.fetchrow(query, *args, **kwargs)

    async def fetchval(self, query: str, *args, **kwargs):
        return await self._conn.fetchval(query, *args, **kwargs)

    async def execute(self, query: str, *args, **kwargs):
        return await self._conn.execute(query, *args, **kwargs)


# ---------------------------------------------------------------------------
# Auto-mark all tests in this directory
# ---------------------------------------------------------------------------


def pytest_collection_modifyitems(items):
    for item in items:
        if "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)

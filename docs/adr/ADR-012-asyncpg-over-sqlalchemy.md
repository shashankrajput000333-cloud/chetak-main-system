# ADR-012: asyncpg Over SQLAlchemy for Database Access

## Status

Accepted

## Date

2026-03-17

## Context

The platform requires sub-millisecond database access for the order path (tick → signal → order → fill) and high-throughput bulk inserts for tick persistence (~31K tps benchmark). Two approaches were considered:

1. **SQLAlchemy async** (via `asyncpg` driver) — ORM with query builder, migrations, session management
2. **Raw `asyncpg`** — Direct PostgreSQL protocol, parameterized SQL, manual connection pooling

The platform has 14 repository ABCs defined in `services/backend/src/repositories/base.py` with a single implementation file `postgres.py` (1,002 lines). All queries use parameterized SQL (`$1`, `$2`) with manual type mapping.

## Decision

Use raw `asyncpg` directly for all database access:

- Connection pool created via `asyncpg.create_pool()` in service lifespan
- All queries use parameterized SQL (no string interpolation)
- Repository pattern provides abstraction (14 ABCs in `base.py`)
- `COPY` protocol used for bulk inserts (tick persistence, OHLCV)
- No ORM, no query builder, no session management layer

## Consequences

### Positive

- Sub-ms query latency (no ORM overhead, no SQL generation)
- `COPY` protocol for bulk inserts (10-100x faster than INSERT for tick data)
- Direct control over connection pool behavior
- Simpler dependency tree (no SQLAlchemy + alembic + engine stack)
- 14 ABCs provide testable interfaces without ORM coupling

### Negative

- Manual SQL in `postgres.py` (1,002 lines — decomposition candidate)
- No automatic schema migration tooling (Alembic used separately with minimal integration)
- Type mapping between Python and PostgreSQL is manual
- Queries not portable across databases (PostgreSQL-specific `$1` syntax)

### Neutral

- TimescaleDB extensions (hypertables, compression) work naturally with raw SQL
- Connection pool monitoring via `pool.get_size()` / `pool.get_idle_size()`

## Alternatives Considered

### Alternative 1: SQLAlchemy async with asyncpg driver

Use SQLAlchemy 2.0 async sessions with the asyncpg backend.

**Why rejected**: ORM overhead adds 0.5-2ms per query. For a trading platform processing ~31K ticks/second, this latency is unacceptable on the hot path. The repository ABC pattern already provides the abstraction that an ORM would give.

### Alternative 2: Tortoise ORM

Python async-first ORM with Django-like models.

**Why rejected**: Less mature ecosystem, limited TimescaleDB support, still adds ORM overhead.

## Implementation Notes

- `postgres.py` is 1,002 lines and is a decomposition target (see `AUDIT_REPORT_2026_03_17.md`)
- All `TIMESTAMPTZ` columns use `datetime.fromtimestamp(epoch_ms/1000, tz=timezone.utc)` for asyncpg
- `asyncpg.copy_records_to_table` requires Python `datetime` objects, not epoch ints
- Connection pool injected via FastAPI dependency injection (`api/deps.py`)

## Related

- ADR-004: TimescaleDB for time-series data
- `services/backend/src/repositories/base.py`: 14 repository ABCs
- `services/backend/src/repositories/postgres.py`: Single implementation (1,002 lines)

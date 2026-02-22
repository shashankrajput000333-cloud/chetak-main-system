# ADR-004: TimescaleDB for Time-Series Data

## Status

Accepted

## Date

2026-02-14

## Context

The Chetak trading platform generates and consumes large volumes of time-series data:

- **Tick data**: 1,000+ ticks/second during market hours across subscribed instruments
- **OHLCV candles**: 1-minute, 5-minute, 15-minute aggregations for indicator calculations
- **Trade logs**: Every order placed, filled, cancelled, with timestamps for audit
- **Margin snapshots**: Periodic captures of margin utilization for compliance reporting
- **Fill records**: Execution details including price, quantity, slippage

This data requires:

1. **Efficient time-range queries**: "Get all RELIANCE ticks between 09:15 and 09:30 IST"
2. **Automatic data lifecycle**: Compress old data, drop data beyond retention window
3. **Standard SQL**: Developers already know PostgreSQL; avoid introducing a new query language
4. **Aggregation functions**: Time-bucketed averages, OHLCV rollups, VWAP calculations
5. **SEBI compliance**: Retain trade logs for regulatory audit periods (minimum 5 years for trades)

## Decision

Use **TimescaleDB** (PostgreSQL extension) as the time-series store. All time-series tables are created as hypertables with appropriate chunk intervals, compression policies, and retention policies.

### Hypertable Configuration

| Table | Chunk Interval | Compression After | Retention |
|-------|---------------|-------------------|-----------|
| `historical_ticks` | 1 day | 7 days | 90 days |
| `ohlcv_1m` | 7 days | 30 days | 1 year |
| `trade_log` | 30 days | 90 days | 5 years (SEBI) |
| `margin_snapshot` | 7 days | 30 days | 1 year |
| `fills` | 7 days | 30 days | 5 years (SEBI) |

### Key Features Used

- **Hypertables**: Automatic partitioning by time, transparent to SQL queries
- **Continuous aggregates**: Materialized views for OHLCV rollups from tick data
- **Compression**: Native columnar compression (10-20x for tick data)
- **Retention policies**: Automated `drop_chunks()` jobs based on table-specific windows
- **`time_bucket()`**: SQL function for time-based aggregation (candlestick queries)

## Consequences

### Positive

- **Standard SQL**: No new query language to learn. All existing PostgreSQL tooling (Alembic, asyncpg, psycopg) works unchanged
- **Automatic partitioning**: Hypertables handle chunk creation/deletion transparently
- **Compression**: 10-20x compression ratio on tick data reduces storage costs significantly
- **Continuous aggregates**: Real-time OHLCV rollups without application-level aggregation code
- **Single database**: No separate time-series database to operate; TimescaleDB runs as a PostgreSQL extension alongside regular relational tables
- **Mature ecosystem**: Grafana integration, pg_dump backup, PostgreSQL replication all work natively

### Negative

- **Extension dependency**: Tied to TimescaleDB extension availability and version compatibility. Must pin TimescaleDB version (currently `2.17.2-pg14`)
- **Chunk management overhead**: Misconfigured chunk intervals can degrade query performance (too small = too many chunks, too large = slow compression)
- **License considerations**: TimescaleDB Community Edition has some feature restrictions compared to Enterprise
- **Version coupling**: Must coordinate PostgreSQL and TimescaleDB version upgrades together

### Neutral

- Docker image uses `timescale/timescaledb:2.17.2-pg14` instead of vanilla `postgres:14`
- Alembic migrations must use `SELECT create_hypertable()` instead of standard DDL for time-series tables
- `infrastructure/timescaledb/init.sql` runs on first container startup

## Alternatives Considered

### Alternative 1: InfluxDB

Purpose-built time-series database with Flux query language and built-in retention policies.

**Why rejected**: Introduces a separate query language (Flux/InfluxQL) that developers must learn. Cannot join time-series data with relational data (users, strategies, orders) without cross-database queries. Smaller ecosystem of Python async drivers. Adds another database to operate and monitor.

### Alternative 2: Plain PostgreSQL with Manual Partitioning

Use PostgreSQL 14 declarative partitioning (`PARTITION BY RANGE`) with manual partition management.

**Why rejected**: Requires custom code for partition creation, compression, and retention. No built-in `time_bucket()` function. No continuous aggregates. Manual partition maintenance is error-prone and must be scheduled via cron or Celery. TimescaleDB automates all of this.

### Alternative 3: QuestDB

High-performance time-series database with SQL support and columnar storage.

**Why rejected**: Less mature ecosystem compared to TimescaleDB. Fewer PostgreSQL-compatible drivers (limited async support). Cannot share a single database instance with relational tables. Smaller community and fewer production references in Indian fintech.

## Implementation Notes

- `infrastructure/timescaledb/init.sql` creates hypertables with `create_hypertable()` and configures compression/retention policies
- Compression policies use `add_compression_policy()` with `compress_after` intervals per table
- Retention policies use `add_retention_policy()` with table-specific windows
- Alembic migration `011_add_projection_tables.py` creates `order_state_log` and `historical_pnl` as hypertables for the CQRS projection layer
- Continuous aggregates for OHLCV rollups are defined in init.sql
- CI uses `timescale/timescaledb:2.17.2-pg14` (pinned to match production Docker image)
- Connection string: `postgresql://chetak:password@vault:5432/chetak` (vault = TimescaleDB container codename)

## Related

- ADR-001: QCLAW architecture (Adapter layer owns database connections)
- ADR-005: Price storage as BIGINT paisa (column types in these tables)
- ADR-006: Event sourcing with Kafka (DB is a projection, not source of truth)
- `infrastructure/timescaledb/init.sql`: Table definitions and policies
- `alembic/versions/`: Migration files for schema changes

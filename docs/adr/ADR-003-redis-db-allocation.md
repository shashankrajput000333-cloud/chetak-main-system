# ADR-003: Redis Database Allocation

## Status

Accepted

## Date

2026-02-14

## Context

The Chetak platform has 6 distinct subsystems that use Redis for different purposes:

- **Celery/Worker**: Task queue broker and result backend (rider, guru, scribe, sentinel)
- **Feed/Ticks**: Real-time market data caching from feed processor (scout)
- **Sessions/Engine**: Strategy engine state, WebSocket sessions, control plane (brain)
- **Cache/Simulation**: General cache, simulation state, paper trading (arena)
- **ML**: Model artifacts, feature caches, inference results (guru)
- **OMS**: Order state, kill switch flags, idempotency keys, position snapshots (forge)

Running all subsystems in a single Redis database (DB 0) causes several problems:

1. **Key collisions**: Generic keys like `position:RELIANCE` could clash between OMS and simulation
2. **No selective flush**: `FLUSHDB` during development wipes all subsystems, not just the target
3. **No independent tuning**: Memory limits, eviction policies, and persistence cannot be configured per-concern
4. **Monitoring blindness**: Cannot attribute memory usage or command rates to specific subsystems
5. **Security**: A compromised subsystem can read/write data belonging to other subsystems

## Decision

Use 6 separate Redis databases on a single Redis instance, with each subsystem assigned a dedicated DB number:

| DB | Purpose | Primary Service | Key Pattern Examples |
|----|---------|-----------------|---------------------|
| 0 | Celery/Worker | rider, guru, scribe, sentinel | `celery-task-meta-*`, `_kombu.*` |
| 1 | Feed/Ticks | scout | `tick:*`, `ohlcv:*`, `feed:status` |
| 2 | Sessions/Engine | brain | `engine:*`, `strategy:*`, `session:*` |
| 3 | Cache/Sim | arena, forge | `cache:*`, `sim:*`, `paper:*` |
| 4 | ML | guru | `model:*`, `features:*`, `inference:*` |
| 5 | OMS | forge | `orders:*`, `positions:*`, `killswitch:*` |

All connections are managed through `RedisManager` from `chetak-infra-common`, which provides lazy, pooled connections keyed by `(db, decode_responses)`.

## Consequences

### Positive

- **Isolation**: Each subsystem has its own keyspace; `FLUSHDB` on DB 3 does not affect OMS state in DB 5
- **Independent monitoring**: `INFO` per-DB shows memory and command stats for each concern
- **Safer development**: Developers can flush cache (DB 3) without killing Celery tasks (DB 0)
- **Single instance simplicity**: One Redis process, one port (6379), one health check
- **Consistent access pattern**: All services use `RedisManager.get(db)` instead of raw `aioredis.from_url()`

### Negative

- **Limited to 16 DBs**: Redis supports DB 0-15 only. With 6 allocated, 10 remain but this could become constraining
- **No per-DB memory limits**: Redis does not support memory caps per database; a runaway tick cache (DB 1) can starve OMS (DB 5)
- **Single point of failure**: All subsystems share one Redis process; if Redis goes down, everything is affected

### Neutral

- Docker Compose environment variables must specify the correct DB number (e.g., `BACKEND_REDIS_URL=redis://pulse:6379/5`)
- Redis Cluster does not support multiple databases, so this decision constrains future scaling to Sentinel-based HA rather than Cluster

## Alternatives Considered

### Alternative 1: Separate Redis Instances Per Concern

Run 6 independent Redis processes (e.g., redis-celery:6379, redis-ticks:6379, redis-oms:6379).

**Why rejected**: Significantly increases operational complexity. Six containers to monitor, six health checks, six memory configurations. Overkill for a development/small-scale trading platform. The overhead of managing 6 Redis instances outweighs the isolation benefits when a single instance with separate DBs provides adequate separation.

### Alternative 2: Key Prefixing in a Single DB

Use a single DB (DB 0) with prefixed keys: `celery:*`, `ticks:*`, `oms:*`.

**Why rejected**: No true isolation. `FLUSHDB` wipes everything. `KEYS *` returns all subsystems. Cannot measure per-subsystem memory usage. Key prefix conventions are enforced only by developer discipline, not by Redis itself. A bug in one service could overwrite keys belonging to another.

### Alternative 3: Redis Cluster

Deploy Redis Cluster with hash slots assigned per concern.

**Why rejected**: Significant operational complexity (minimum 6 nodes for a production cluster). Multi-key operations (MGET, pipelines) restricted to same hash slot. Overkill for a platform that currently runs on a single server. Redis Cluster can be adopted later if the platform scales beyond a single instance.

## Implementation Notes

- `RedisManager` in `chetak-infra-common` provides `get(db: int, decode_responses: bool = True) -> Redis` with lazy connection pooling
- Connections are keyed by `(db, decode_responses)` tuple to avoid creating duplicate pools
- All services import from `chetak-infra-common`; backend's `redis_client.py` is a thin re-export for backward compatibility
- Docker Compose configures DB numbers via environment variables (e.g., `CELERY_BROKER_URL=redis://pulse:6379/0`, `BACKEND_REDIS_URL=redis://pulse:6379/5`)
- worker-compliance (sentinel) uses DB 5, not DB 0, because it needs access to OMS data for OTR calculations

## Current State (2026-02-24)

All DB allocations remain as decided. Current key patterns:

- See root `CLAUDE.md` Redis DB Allocation table (source of truth for DB numbers)
- See `docs/DATA_FLOWS.md` Section 1 for expanded key patterns per DB
- DB 2 is "Sessions/Engine" — includes strategy subscriptions, config pub/sub, and identity service tokens
- DB 3 is "Cache/Sim" — also used for instrument cache (`instruments:{exchange}:{symbol}`)

## Related

- ADR-001: QCLAW architecture (Adapter layer owns Redis connections)
- `packages/chetak-infra-common/src/chetak_infra_common/redis_manager.py`: RedisManager implementation
- `infrastructure/docker/docker-compose.yml`: DB number configuration in environment variables

# Infrastructure - Claude Code Context

> Auto-loaded when working in `infrastructure/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
# Full stack (14 containers default, 18 with all profiles)
docker compose -f infrastructure/docker/docker-compose.yml up -d

# Infrastructure only
docker compose -f infrastructure/docker/docker-compose.yml up -d vault pulse herald

# With monitoring (Loki, Promtail, Tempo)
docker compose -f infrastructure/docker/docker-compose.yml --profile monitoring-full up -d

# With Telegram bot
docker compose -f infrastructure/docker/docker-compose.yml --profile telegram up -d

# Build shared deps-base + all services
./scripts/build.sh
./scripts/build.sh --deps-only    # Only rebuild deps-base
./scripts/build.sh --no-deps      # Only rebuild service images
```

## Docker Compose Profiles

| Profile | Containers Added | When to Use |
|---------|-----------------|-------------|
| _(default)_ | 14 containers: vault, pulse, herald + init, 4 services + 2 inits, 4 workers, visor, watchtower, mirror | Development |
| `monitoring-full` | +3: chronicle (Loki), tracker (Promtail), tracer (Tempo) | Performance debugging |
| `telegram` | +1: messenger | Notifications |

## Container Boot Order & Dependencies

```
Tier 1: vault, pulse, herald (no dependencies)
  ↓
Tier 2: herald-init (depends: herald), vault waits for healthcheck
  ↓
Tier 3: forge-init (depends: vault healthy) — runs DB migrations + seeds
  ↓
Tier 4: forge, scout, brain, arena (depend: vault, pulse, herald healthy)
  ↓
Tier 5: rider, guru, scribe, sentinel (depend: forge-init completed)
  ↓
Tier 6: visor (depends: forge healthy)
```

**Init containers** (run once and exit):
- `herald-init`: Creates Kafka topics via `kafka-topics` (NOT `kafka-topics.sh` — Confluent images use no `.sh` extension)
- `forge-init`: Runs Alembic migrations + seed data. Scribe depends on this completing.

## Build Chain: deps-base

```
Dockerfile.deps-base
  ├── Python 3.12-slim base
  ├── Installs ALL shared packages to /install prefix:
  │   chetak-models, chetak-events, chetak-config-common,
  │   chetak-infra-common, chetak-analytics-common,
  │   chetak-risk-common, chetak-strategies, chetak-stubs,
  │   chetak-projections
  └── Service Dockerfiles: FROM deps-base, COPY own src/ + requirements.txt

```

**Key rule**: Shared packages must NOT be in service `requirements.txt` — they're pre-installed in deps-base `/install` prefix. Only use `requirements-dev.txt` with `-e ../../packages/<name>` for local development.

## TimescaleDB (init.sql)

### Schema Layout (4 schemas, 39 tables)

| Schema | Tables | Purpose |
|--------|--------|---------|
| `public` | users, strategies, strategy_sessions, orders, fills, fills_outbox, positions, corporate_actions, broker_credentials, risk_policies, strategy_versions, trade_journal, instruments, fundamental_data, audit_log, algo_registry, trade_log, margin_snapshot, backtest_results, walk_forward_results, paper_trading_sessions, monte_carlo_results, risk_snapshots, performance_reports, options_chain_cache, order_state_log, historical_pnl | Core trading |
| `market_data` | historical_ticks, ohlcv_1m, ohlcv_5m, ohlcv_15m, ohlcv_30m, ohlcv_1h, ohlcv_daily, data_quality | TimescaleDB hypertables |
| `ml_features` | feature_vectors, download_log | ML pipeline + data audit |
| `analytics` | strategy_performance, parity_fills | Performance tracking + parity analysis |

### Data Type Conventions

- **Timestamps**: `TIMESTAMPTZ` everywhere (PostgreSQL stores as UTC, converts to IST on display). Column name convention: `created_at`, `updated_at`, `timestamp`.
- **Prices**: `NUMERIC(15,2)` in DB (paisa precision). Application uses `Decimal`.
- **IDs**: `TEXT` primary keys for strategies, `BIGINT GENERATED ALWAYS` for orders/fills.
- **JSONB blobs**: `strategies.parameters` (all strategy config), `risk_policies.engine` (engine-specific limits).

### Hypertable Partitioning

```sql
SELECT create_hypertable('market_data.ohlcv_1m', 'timestamp', chunk_time_interval => INTERVAL '1 day');
SELECT create_hypertable('market_data.ohlcv_daily', 'timestamp', chunk_time_interval => INTERVAL '1 month');
```

Sub-minute data: 1-day chunks. Daily data: 1-month chunks. Compression enabled after 7 days.

## Network & Volumes

- **Single network**: `chetak-infra` (bridge mode). All containers communicate by service name.
- **Named volumes**: `vault-data` (PostgreSQL), `pulse-data` (Redis AOF), `herald-data` (Kafka KRaft logs).
- **Container naming**: All prefixed `chetak-`: `chetak-vault`, `chetak-pulse`, etc. Never use bare names.

## Resource Limits (Default)

| Container | CPU | Memory | Why |
|-----------|-----|--------|-----|
| vault | 2.0 | 4G | TimescaleDB shared_buffers + work_mem |
| pulse | 1.0 | 1G | Redis maxmemory 1gb + AOF |
| herald | 2.0 | 4G | Kafka JVM heap (KRaft mode) |
| scout | 3.0 | 4G | 4 broker WS + tick normalization + Kafka writes |
| forge | 2.0 | 2G | OMS guard chain + REST API |
| brain | 2.0 | 2G | Strategy eval + ML inference |
| rider | 2.0 | 2G | Celery worker + HistoricalWriter + Beat |
| guru | 2.0 | 4G | ML training (GPU not configured in dev) |
| arena | 2.0 | 2G | Backtesting + Monte Carlo |
| scribe | 1.0 | 1G | Kafka projection consumer |
| sentinel | 0.5 | 512M | OTR compliance loop |
| visor | 0.5 | 512M | nginx + static frontend |

## Gotchas

### Docker Compose
- **Docker DNS on RHEL/AlmaLinux**: Default Docker bridge network inherits host DNS via `/etc/resolv.conf`, but CWP's named (BIND) on localhost:53 blocks Docker's DNS. Fix: add `"dns": ["8.8.8.8", "8.8.4.4", "1.1.1.1"]` to `/etc/docker/daemon.json`.
- **Docker DNS vs BIND conflict (2026-03-23)**: Even with daemon.json DNS configured, BIND's `listen-on { any; }` intercepts container queries on Docker bridge gateway IPs (`172.x.0.1:53`) with `recursion no` → external DNS fails. **Fix**: `systemctl restart docker` to re-create resolver chains. Recurs after `csf -r`, `systemctl restart named`, or reboot. See `infrastructure/vps/SERVER.md` Docker DNS section.
- **CSF port management**: VPS uses CSF (not firewalld). Chetak ports must be in `/etc/csf/csf.conf` TCP_IN. After edit: `csf -r` to reload. Current Chetak ports: 3000,3001,8000,8001,8002,8003,9090.
- **OTLP endpoints disabled by default**: `*_OTLP_ENDPOINT` env vars are empty unless `monitoring-full` profile is active. Services degrade gracefully (tracing disabled).
- **`kafka-topics` not `kafka-topics.sh`**: Confluent Kafka image uses `kafka-topics` binary directly. Using `.sh` suffix fails silently.
- **Scribe depends on forge-init**: `worker-projection` has `forge-init: condition: service_completed_successfully`. Removing this causes table-not-found crashes.
- **Rider and guru depend on forge-init**: Both need DB tables created by Alembic migrations. Without `forge-init: condition: service_completed_successfully`, cold boot races cause "relation does not exist" errors.
- **nginx.conf hostnames baked in**: `services/frontend/nginx.conf` has `proxy_pass http://forge:8000`. Must rebuild visor image after hostname changes.
- **Monitoring config hostnames**: 5 files in `monitoring/` contain Docker hostnames. Check all when renaming services.
- **Project name**: `name: chetak` in docker-compose.yml. All volume/network names are prefixed `chetak_`.

### Database
- **init.sql vs Alembic**: Docker uses `init.sql` on first boot (empty DB). Alembic runs on subsequent boots via forge-init. New migrations MUST also update init.sql.
- **NULL unique constraint**: PostgreSQL treats NULLs as distinct in UNIQUE indexes. Use `WHERE NOT EXISTS` instead of `ON CONFLICT` for equity instrument rows.
- **asyncpg DSN format**: `asyncpg.create_pool()` only accepts `postgresql://` scheme, NOT `postgresql+asyncpg://`. Strip the dialect.
- **strategies table JSONB**: `parameters` column is JSONB blob containing `symbols`, `risk_budget`, `max_position_size`, and strategy-specific params. `is_active` boolean (not `enabled`). No separate columns for these fields.

### IST Convention
All crontab schedules, log timestamps, and market session checks use IST (UTC+5:30). India has NO daylight saving time. Hardcode `Asia/Kolkata` timezone, never use UTC offsets that might drift.

### Redis Configuration
```
maxmemory 1gb
maxmemory-policy allkeys-lru
appendonly yes
stream-node-max-entries 100
notify-keyspace-events Ex    # Expired key notifications for TTL-based features
```

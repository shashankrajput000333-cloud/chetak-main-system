# ADR-010: Consolidate Alembic Migration Directories

## Status

Proposed

## Date

2026-03-17

## Context

The repository has two Alembic migration directories:

1. **Root `alembic/`** — 11 migration files, `alembic.ini` pointing to `postgresql://chetak:chetak@localhost:5432/chetak_trading`
2. **`services/backend/alembic/`** — 1 baseline migration (`001_baseline`), used by `forge-init` container in Docker

Docker uses `infrastructure/timescaledb/init.sql` on first boot (39 tables across 4 schemas). The root Alembic directory was created early in development but is not used by any Docker service or CI job. The `forge-init` container runs the backend Alembic baseline only.

This creates confusion:
- Developers may run `alembic upgrade head` from root, creating an inconsistent schema
- New migrations could be added to either directory
- No process enforces that `init.sql` stays in sync with either Alembic directory

## Decision

1. Mark root `alembic/` as **DEPRECATED** with a comment in `alembic.ini`
2. All future migrations go to `services/backend/alembic/`
3. Any new migration MUST also update `infrastructure/timescaledb/init.sql`
4. Root `alembic/` will be removed in a future cleanup sprint once we verify no tooling depends on it

## Consequences

### Positive

- Single source of truth for migrations
- Reduces confusion for new contributors
- Aligns with Docker-first deployment model

### Negative

- Root Alembic still exists (deprecated, not deleted) to avoid breaking any unknown tooling
- Manual sync between Alembic and init.sql remains necessary

### Neutral

- Docker first-boot still uses init.sql, not Alembic
- Alembic is primarily for incremental schema changes on existing databases

## Alternatives Considered

### Alternative 1: Delete root alembic/ immediately

Remove the directory entirely.

**Why rejected**: Risk of breaking unknown local developer workflows. Deprecation-first is safer.

### Alternative 2: Merge both into root alembic/

Move backend migrations to root and make forge-init use root.

**Why rejected**: Per-service Alembic directories follow QCLAW service ownership. Backend owns its schema.

## Implementation Notes

- Add deprecation comment to `alembic/alembic.ini` (3-line header)
- Document in CLAUDE.md gotchas section
- Future: delete root `alembic/` after 1 sprint with no usage

## Related

- ADR-004: TimescaleDB for time-series data
- `infrastructure/timescaledb/init.sql`: Docker schema source of truth
- `services/backend/alembic/`: Active migration directory

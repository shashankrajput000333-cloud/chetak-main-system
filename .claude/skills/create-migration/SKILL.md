---
name: create-migration
description: Create an Alembic database migration for the Chetak backend service
user-invocable: true
disable-model-invocation: true
arguments:
  - name: description
    description: Short description of the migration (used in filename and revision message)
    required: true
---

# Create Alembic Migration

Generate a new Alembic migration file for the Chetak backend (vault/TimescaleDB).

## Context

- **Alembic root**: `services/backend/`
- **Config**: `services/backend/alembic.ini`
- **Env**: `services/backend/alembic/env.py` (async engine, raw SQL -- no ORM metadata)
- **Versions dir**: `services/backend/alembic/versions/`
- **Note**: Canonical SQL scripts (001-011, 3-digit prefix) also exist at `alembic/versions/` in the repo root as reference copies. The active Alembic runtime uses `services/backend/alembic/versions/` (4-digit prefix). These two directories use different naming conventions and are not kept in automatic sync.
- **DB**: TimescaleDB (PostgreSQL 14) at `vault:5432/trading_db`
- **Migrations are raw SQL** -- use `op.execute()` with SQL strings, not SQLAlchemy ORM ops

## Workflow

### Step 1: Understand the change

Ask the user (or use the `description` argument) to determine:
- What table(s) are being created, altered, or dropped?
- What columns, indexes, or constraints are involved?
- Is this a TimescaleDB hypertable (needs `SELECT create_hypertable(...)`)?

### Step 2: Check existing migrations

Read existing migration files in `services/backend/alembic/versions/` to:
- Find the latest `revision` ID (this becomes `down_revision` for the new migration)
- Verify no conflicting migration already exists for this change
- Follow the naming convention: `NNNN_description.py` (e.g., `0002_add_fundamental_data.py`)

### Step 3: Generate the migration file

Create a new file in `services/backend/alembic/versions/` following this template:

```python
"""<description>

Revision ID: <random 12-char hex>
Revises: <previous revision ID>
Create Date: <current date>
"""
from __future__ import annotations

from alembic import op

# revision identifiers
revision = "<random 12-char hex>"
down_revision = "<previous revision ID>"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        -- SQL here
    """)


def downgrade() -> None:
    op.execute("""
        -- Reverse SQL here
    """)
```

### Step 4: Validate

1. Read the generated file to verify SQL syntax
2. If vault container is running, offer to test with:
   ```bash
   cd services/backend && python -m alembic upgrade head --sql
   ```
   This generates the SQL without executing it (offline mode).

## Rules

- Always include both `upgrade()` and `downgrade()` functions
- Use `IF NOT EXISTS` / `IF EXISTS` where appropriate for idempotency
- For TimescaleDB hypertables, add `SELECT create_hypertable(...)` in upgrade and `DROP TABLE` in downgrade
- Use `op.execute()` with raw SQL strings -- the project does NOT use SQLAlchemy ORM metadata
- Increment the migration number prefix from the last existing migration
- Generate a random 12-character hex string for the revision ID

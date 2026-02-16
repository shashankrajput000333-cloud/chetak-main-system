"""Initial baseline -- schema managed by init.sql.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-02-16

This is a baseline migration that marks the initial schema as already applied.
The actual schema is managed by infrastructure/timescaledb/init.sql and applied
via the docker-entrypoint-initdb.d mechanism.
"""
from __future__ import annotations

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Schema already applied via init.sql -- nothing to do."""
    pass


def downgrade() -> None:
    """Cannot downgrade baseline."""
    pass

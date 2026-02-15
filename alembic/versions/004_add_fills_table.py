"""Add fills table for order fill tracking.

Revision ID: 004
Revises: 003
Create Date: 2026-02-14
"""
from typing import Sequence, Union

from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS fills (
            id              SERIAL PRIMARY KEY,
            fill_id         VARCHAR(128) NOT NULL UNIQUE,
            order_id        VARCHAR(128) NOT NULL,
            symbol          VARCHAR(64) NOT NULL,
            side            VARCHAR(8) NOT NULL,
            quantity         INTEGER NOT NULL DEFAULT 0,
            price_paisa     BIGINT NOT NULL DEFAULT 0,
            timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            broker_fill_id  VARCHAR(128) NOT NULL DEFAULT ''
        );

        CREATE INDEX idx_fills_order_id ON fills(order_id);
        CREATE INDEX idx_fills_fill_id ON fills(fill_id);
        CREATE INDEX idx_fills_timestamp ON fills(timestamp DESC);
        CREATE INDEX idx_fills_symbol ON fills(symbol);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS fills CASCADE;")

"""Add trade_log and reporting tables for SEBI compliance.

Revision ID: 002
Revises: 001
Create Date: 2025-06-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Trade log for SEBI export
    op.execute("""
        CREATE TABLE IF NOT EXISTS trade_log (
            id              BIGSERIAL PRIMARY KEY,
            order_id        VARCHAR(128) NOT NULL,
            trade_id        VARCHAR(128),
            timestamp       TIMESTAMPTZ NOT NULL,
            fill_timestamp  TIMESTAMPTZ,
            symbol          VARCHAR(32) NOT NULL,
            exchange        VARCHAR(16) DEFAULT 'NSE',
            segment         VARCHAR(8) DEFAULT 'EQ',
            side            VARCHAR(8) NOT NULL,
            quantity         INTEGER NOT NULL,
            order_price     NUMERIC(14,4),
            fill_price      NUMERIC(14,4),
            order_type      VARCHAR(16) DEFAULT 'MARKET',
            product_type    VARCHAR(8) DEFAULT 'MIS',
            status          VARCHAR(32) NOT NULL,
            broker          VARCHAR(32),
            strategy_id     VARCHAR(128),
            strategy_name   VARCHAR(128),
            brokerage       NUMERIC(14,4) DEFAULT 0,
            stt             NUMERIC(14,4) DEFAULT 0,
            exchange_charges NUMERIC(14,4) DEFAULT 0,
            gst             NUMERIC(14,4) DEFAULT 0,
            sebi_fee        NUMERIC(14,4) DEFAULT 0,
            stamp_duty      NUMERIC(14,4) DEFAULT 0,
            total_charges   NUMERIC(14,4) DEFAULT 0,
            net_value       NUMERIC(14,4) DEFAULT 0,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX idx_trade_log_symbol ON trade_log(symbol);
        CREATE INDEX idx_trade_log_timestamp ON trade_log(timestamp DESC);
        CREATE INDEX idx_trade_log_strategy ON trade_log(strategy_id);
        CREATE INDEX idx_trade_log_status ON trade_log(status);
    """)

    # Margin snapshots
    op.execute("""
        CREATE TABLE IF NOT EXISTS margin_snapshot (
            id              BIGSERIAL PRIMARY KEY,
            timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            broker          VARCHAR(32) NOT NULL,
            total_available NUMERIC(14,2) NOT NULL,
            total_used      NUMERIC(14,2) NOT NULL,
            utilization_pct NUMERIC(5,2),
            by_strategy     JSONB,
            by_segment      JSONB
        );

        CREATE INDEX idx_margin_snapshot_ts ON margin_snapshot(timestamp DESC);
        CREATE INDEX idx_margin_snapshot_broker ON margin_snapshot(broker);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS margin_snapshot CASCADE;")
    op.execute("DROP TABLE IF EXISTS trade_log CASCADE;")

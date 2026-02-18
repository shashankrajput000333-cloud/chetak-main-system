"""011 -- Add tables for event sourcing projections.

Creates:
1. order_state_log: Tracks all order state transitions (used by OrderLifecycle)
2. historical_pnl: Stores realized P&L from closed positions (used by PnLView projection)

Revision ID: 011
"""
from __future__ import annotations

revision = "011"
down_revision = "010"


UPGRADE_SQL = """
-- ---------------------------------------------------------------------------
-- 1. Order state transition log (OrderLifecycle writes here)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS order_state_log (
    id            BIGSERIAL PRIMARY KEY,
    order_id      UUID NOT NULL,
    from_state    VARCHAR(20) NOT NULL,
    to_state      VARCHAR(20) NOT NULL,
    reason        TEXT DEFAULT '',
    user_id       INTEGER,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_order_state_log_order_id
    ON order_state_log (order_id);

CREATE INDEX IF NOT EXISTS idx_order_state_log_created_at
    ON order_state_log (created_at DESC);

-- ---------------------------------------------------------------------------
-- 2. Historical P&L table (PnLView projection writes here)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS historical_pnl (
    time             TIMESTAMPTZ NOT NULL,
    user_id          VARCHAR(100) NOT NULL,
    symbol           VARCHAR(100) NOT NULL,
    realized_pnl     DOUBLE PRECISION NOT NULL DEFAULT 0,
    entry_price      DOUBLE PRECISION NOT NULL DEFAULT 0,
    exit_price       DOUBLE PRECISION NOT NULL DEFAULT 0,
    holding_seconds  DOUBLE PRECISION NOT NULL DEFAULT 0
);

-- Convert to TimescaleDB hypertable for efficient time-series queries
SELECT create_hypertable('historical_pnl', 'time', if_not_exists => TRUE);

CREATE INDEX IF NOT EXISTS idx_historical_pnl_user_time
    ON historical_pnl (user_id, time DESC);

CREATE INDEX IF NOT EXISTS idx_historical_pnl_symbol
    ON historical_pnl (symbol, time DESC);
"""


DOWNGRADE_SQL = """
DROP TABLE IF EXISTS historical_pnl;
DROP TABLE IF EXISTS order_state_log;
"""


def upgrade(conn) -> None:
    conn.execute(UPGRADE_SQL)


def downgrade(conn) -> None:
    conn.execute(DOWNGRADE_SQL)

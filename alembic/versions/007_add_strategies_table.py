"""Add strategies table for strategy configuration persistence.

Stores strategy definitions including parameters, risk budget, symbol
allocation, and enabled/disabled state.

Revision ID: 007
Revises: 006
Create Date: 2026-02-14
"""
from typing import Sequence, Union

from alembic import op

revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS strategies (
            id                  SERIAL PRIMARY KEY,
            strategy_id         VARCHAR(128)     NOT NULL,
            name                VARCHAR(256)     NOT NULL,
            strategy_type       VARCHAR(64)      NOT NULL DEFAULT '',
            symbols             JSONB            NOT NULL DEFAULT '[]',
            params              JSONB            NOT NULL DEFAULT '{}',
            enabled             BOOLEAN          NOT NULL DEFAULT TRUE,
            risk_budget         NUMERIC(14,2)    NOT NULL DEFAULT 50000.00,
            max_position_size   INTEGER          NOT NULL DEFAULT 100,
            created_at          BIGINT           NOT NULL DEFAULT (EXTRACT(EPOCH FROM NOW()) * 1000)::BIGINT,
            updated_at          BIGINT           NOT NULL DEFAULT (EXTRACT(EPOCH FROM NOW()) * 1000)::BIGINT,

            CONSTRAINT uq_strategies_strategy_id UNIQUE (strategy_id),
            CONSTRAINT chk_strategies_risk_budget CHECK (risk_budget >= 0),
            CONSTRAINT chk_strategies_max_position CHECK (max_position_size > 0)
        );

        -- Primary lookup
        CREATE INDEX idx_strategies_strategy_id ON strategies(strategy_id);
        -- Listing enabled strategies (hot path for orchestrator)
        CREATE INDEX idx_strategies_enabled ON strategies(enabled)
            WHERE enabled = TRUE;
        -- By type (filtering in dashboard)
        CREATE INDEX idx_strategies_type ON strategies(strategy_type);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS strategies CASCADE;")

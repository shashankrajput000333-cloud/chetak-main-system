"""Add orders table for OMS persistence.

Stores every order submitted through the trading endpoints and OMS gateway.
Uses BIGINT for price_paisa (paisa = 1/100 INR) for precision compliance
with SEBI regulations that forbid floating-point price representation.

Revision ID: 006
Revises: 005
Create Date: 2026-02-14
"""
from typing import Sequence, Union

from alembic import op

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id              BIGSERIAL PRIMARY KEY,
            order_id        VARCHAR(128) NOT NULL,
            symbol          VARCHAR(64)  NOT NULL,
            side            VARCHAR(8)   NOT NULL,
            quantity        INTEGER      NOT NULL,
            price_paisa     BIGINT       NOT NULL DEFAULT 0,
            order_type      VARCHAR(16)  NOT NULL DEFAULT 'MARKET',
            status          VARCHAR(32)  NOT NULL DEFAULT 'new',
            user_id         VARCHAR(128) NOT NULL DEFAULT '',
            strategy_id     VARCHAR(128) NOT NULL DEFAULT '',
            broker_order_id VARCHAR(128) NOT NULL DEFAULT '',
            idempotency_key VARCHAR(256) DEFAULT NULL,
            created_at      BIGINT       NOT NULL DEFAULT (EXTRACT(EPOCH FROM NOW()) * 1000)::BIGINT,
            updated_at      BIGINT       NOT NULL DEFAULT (EXTRACT(EPOCH FROM NOW()) * 1000)::BIGINT,

            CONSTRAINT uq_orders_order_id UNIQUE (order_id),
            CONSTRAINT chk_orders_side CHECK (side IN ('buy', 'sell')),
            CONSTRAINT chk_orders_quantity CHECK (quantity > 0),
            CONSTRAINT chk_orders_status CHECK (
                status IN ('new', 'submitted', 'accepted', 'partial', 'filled',
                           'cancelled', 'rejected', 'expired', 'error')
            )
        );

        -- Primary lookup
        CREATE INDEX idx_orders_order_id ON orders(order_id);
        -- Filter by status (dashboard & monitoring)
        CREATE INDEX idx_orders_status ON orders(status);
        -- Filter by symbol (trading view)
        CREATE INDEX idx_orders_symbol ON orders(symbol);
        -- Filter by user (multi-user)
        CREATE INDEX idx_orders_user_id ON orders(user_id);
        -- Chronological listing
        CREATE INDEX idx_orders_created_at ON orders(created_at DESC);
        -- Idempotency dedup lookup
        CREATE UNIQUE INDEX idx_orders_idempotency ON orders(idempotency_key)
            WHERE idempotency_key IS NOT NULL;
        -- Composite: active orders per symbol (hot path for risk checks)
        CREATE INDEX idx_orders_symbol_active ON orders(symbol, status)
            WHERE status NOT IN ('filled', 'cancelled', 'rejected', 'expired', 'error');
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS orders CASCADE;")

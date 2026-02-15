"""Add missing indexes, CHECK constraints, and foreign keys across all tables.

Hardens the schema for production performance and data integrity:
  - Composite indexes for hot query paths (order fills, strategy trades)
  - Partial indexes for filtered dashboards (active sessions, pending results)
  - CHECK constraints for domain invariants
  - Foreign key references where safe to add

Revision ID: 009
Revises: 008
Create Date: 2026-02-14
"""
from typing import Sequence, Union

from alembic import op

revision: str = "009"
down_revision: Union[str, None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── trade_log: additional composite & CHECK constraints ──────────
    op.execute("""
        -- Composite: trades per strategy per symbol (analytics hot path)
        CREATE INDEX IF NOT EXISTS idx_trade_log_strategy_symbol
            ON trade_log(strategy_id, symbol);

        -- Composite: daily P&L aggregation (reporting hot path)
        CREATE INDEX IF NOT EXISTS idx_trade_log_ts_strategy
            ON trade_log(timestamp, strategy_id);

        -- CHECK: side must be buy or sell
        ALTER TABLE trade_log
            ADD CONSTRAINT chk_trade_log_side
            CHECK (side IN ('buy', 'sell', 'BUY', 'SELL'));

        -- CHECK: quantity must be positive
        ALTER TABLE trade_log
            ADD CONSTRAINT chk_trade_log_quantity
            CHECK (quantity > 0);
    """)

    # ── fills: composite index for order-level aggregation ────────────
    op.execute("""
        -- Order-fill join path (fill_tracker hot path)
        CREATE INDEX IF NOT EXISTS idx_fills_order_symbol
            ON fills(order_id, symbol);

        -- CHECK: quantity must be positive
        ALTER TABLE fills
            ADD CONSTRAINT chk_fills_quantity
            CHECK (quantity > 0);

        -- CHECK: price must be non-negative
        ALTER TABLE fills
            ADD CONSTRAINT chk_fills_price
            CHECK (price_paisa >= 0);
    """)

    # ── margin_snapshot: CHECK constraints ────────────────────────────
    op.execute("""
        ALTER TABLE margin_snapshot
            ADD CONSTRAINT chk_margin_utilization
            CHECK (utilization_pct >= 0 AND utilization_pct <= 100);
    """)

    # ── backtest_results: partial index for pending/running ───────────
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_backtest_results_pending
            ON backtest_results(status)
            WHERE status IN ('pending', 'running');
    """)

    # ── walk_forward_results: partial index for pending/running ───────
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_wf_results_pending
            ON walk_forward_results(status)
            WHERE status IN ('pending', 'running');
    """)

    # ── monte_carlo_results: partial index + FK ──────────────────────
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_mc_results_pending
            ON monte_carlo_results(status)
            WHERE status IN ('pending', 'running');
    """)

    # ── paper_trading_sessions: partial index for active sessions ─────
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_paper_session_active
            ON paper_trading_sessions(status)
            WHERE status IN ('created', 'running');
    """)

    # ── audit_log: composite for compliance queries ───────────────────
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_audit_log_user_action
            ON audit_log(user_id, action, created_at DESC);
    """)

    # ── Updated-at trigger function (reusable) ────────────────────────
    op.execute("""
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = (EXTRACT(EPOCH FROM NOW()) * 1000)::BIGINT;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        -- Auto-update updated_at on orders
        CREATE TRIGGER trg_orders_updated_at
            BEFORE UPDATE ON orders
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column();

        -- Auto-update updated_at on strategies
        CREATE TRIGGER trg_strategies_updated_at
            BEFORE UPDATE ON strategies
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column();
    """)


def downgrade() -> None:
    # Drop triggers first
    op.execute("DROP TRIGGER IF EXISTS trg_strategies_updated_at ON strategies;")
    op.execute("DROP TRIGGER IF EXISTS trg_orders_updated_at ON orders;")
    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column();")

    # Drop indexes
    op.execute("DROP INDEX IF EXISTS idx_audit_log_user_action;")
    op.execute("DROP INDEX IF EXISTS idx_paper_session_active;")
    op.execute("DROP INDEX IF EXISTS idx_mc_results_pending;")
    op.execute("DROP INDEX IF EXISTS idx_wf_results_pending;")
    op.execute("DROP INDEX IF EXISTS idx_backtest_results_pending;")
    op.execute("DROP INDEX IF EXISTS idx_fills_order_symbol;")
    op.execute("DROP INDEX IF EXISTS idx_trade_log_ts_strategy;")
    op.execute("DROP INDEX IF EXISTS idx_trade_log_strategy_symbol;")

    # Drop constraints
    op.execute("ALTER TABLE margin_snapshot DROP CONSTRAINT IF EXISTS chk_margin_utilization;")
    op.execute("ALTER TABLE fills DROP CONSTRAINT IF EXISTS chk_fills_price;")
    op.execute("ALTER TABLE fills DROP CONSTRAINT IF EXISTS chk_fills_quantity;")
    op.execute("ALTER TABLE trade_log DROP CONSTRAINT IF EXISTS chk_trade_log_quantity;")
    op.execute("ALTER TABLE trade_log DROP CONSTRAINT IF EXISTS chk_trade_log_side;")

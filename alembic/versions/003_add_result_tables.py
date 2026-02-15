"""Add result tables for backtest, walk-forward, paper trading, monte carlo,
risk snapshots, performance reports, and options chain cache.

Revision ID: 003
Revises: 002
Create Date: 2025-06-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Backtest results
    op.execute("""
        CREATE TABLE IF NOT EXISTS backtest_results (
            id              SERIAL PRIMARY KEY,
            result_uid      VARCHAR(128) NOT NULL UNIQUE,
            strategy_name   VARCHAR(128) NOT NULL DEFAULT '',
            config          JSONB NOT NULL DEFAULT '{}',
            metrics         JSONB NOT NULL DEFAULT '{}',
            equity_curve    JSONB NOT NULL DEFAULT '[]',
            trades          JSONB NOT NULL DEFAULT '[]',
            status          VARCHAR(32) NOT NULL DEFAULT 'pending',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX idx_backtest_results_uid ON backtest_results(result_uid);
        CREATE INDEX idx_backtest_results_created ON backtest_results(created_at DESC);
    """)

    # 2. Walk-forward results
    op.execute("""
        CREATE TABLE IF NOT EXISTS walk_forward_results (
            id                  SERIAL PRIMARY KEY,
            result_uid          VARCHAR(128) NOT NULL UNIQUE,
            strategy_name       VARCHAR(128) NOT NULL DEFAULT '',
            config              JSONB NOT NULL DEFAULT '{}',
            windows             JSONB NOT NULL DEFAULT '[]',
            aggregated_metrics  JSONB NOT NULL DEFAULT '{}',
            status              VARCHAR(32) NOT NULL DEFAULT 'pending',
            created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX idx_wf_results_uid ON walk_forward_results(result_uid);
        CREATE INDEX idx_wf_results_created ON walk_forward_results(created_at DESC);
    """)

    # 3. Paper trading sessions
    op.execute("""
        CREATE TABLE IF NOT EXISTS paper_trading_sessions (
            id              SERIAL PRIMARY KEY,
            session_uid     VARCHAR(128) NOT NULL UNIQUE,
            strategy_name   VARCHAR(128) NOT NULL DEFAULT '',
            symbols         JSONB NOT NULL DEFAULT '[]',
            status          VARCHAR(32) NOT NULL DEFAULT 'created',
            portfolio       JSONB NOT NULL DEFAULT '{}',
            initial_capital DOUBLE PRECISION NOT NULL DEFAULT 1000000.0,
            started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            stopped_at      TIMESTAMPTZ
        );

        CREATE INDEX idx_paper_session_uid ON paper_trading_sessions(session_uid);
        CREATE INDEX idx_paper_session_status ON paper_trading_sessions(status);
    """)

    # 4. Monte Carlo results
    op.execute("""
        CREATE TABLE IF NOT EXISTS monte_carlo_results (
            id              SERIAL PRIMARY KEY,
            result_uid      VARCHAR(128) NOT NULL UNIQUE,
            backtest_id     INTEGER REFERENCES backtest_results(id) ON DELETE SET NULL,
            config          JSONB NOT NULL DEFAULT '{}',
            result          JSONB NOT NULL DEFAULT '{}',
            status          VARCHAR(32) NOT NULL DEFAULT 'pending',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX idx_mc_results_uid ON monte_carlo_results(result_uid);
        CREATE INDEX idx_mc_results_created ON monte_carlo_results(created_at DESC);
    """)

    # 5. Risk snapshots (consider SELECT create_hypertable if TimescaleDB available)
    op.execute("""
        CREATE TABLE IF NOT EXISTS risk_snapshots (
            id              SERIAL PRIMARY KEY,
            snapshot_uid    VARCHAR(128) NOT NULL UNIQUE,
            timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            var_result      JSONB NOT NULL DEFAULT '{}',
            stress_result   JSONB NOT NULL DEFAULT '{}',
            concentration   JSONB NOT NULL DEFAULT '{}',
            correlations    JSONB NOT NULL DEFAULT '{}'
        );

        CREATE INDEX idx_risk_snap_ts ON risk_snapshots(timestamp DESC);
        CREATE INDEX idx_risk_snap_uid ON risk_snapshots(snapshot_uid);
    """)

    # 6. Performance reports
    op.execute("""
        CREATE TABLE IF NOT EXISTS performance_reports (
            id              SERIAL PRIMARY KEY,
            report_uid      VARCHAR(128) NOT NULL UNIQUE,
            period          VARCHAR(32) NOT NULL DEFAULT '',
            attribution     JSONB NOT NULL DEFAULT '{}',
            monthly         JSONB NOT NULL DEFAULT '{}',
            by_strategy     JSONB NOT NULL DEFAULT '{}',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX idx_perf_report_uid ON performance_reports(report_uid);
        CREATE INDEX idx_perf_report_created ON performance_reports(created_at DESC);
    """)

    # 7. Options chain cache
    op.execute("""
        CREATE TABLE IF NOT EXISTS options_chain_cache (
            id              SERIAL PRIMARY KEY,
            symbol          VARCHAR(32) NOT NULL,
            expiry          DATE NOT NULL,
            chain_data      JSONB NOT NULL DEFAULT '{}',
            fetched_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE UNIQUE INDEX idx_options_cache_sym_exp ON options_chain_cache(symbol, expiry);
        CREATE INDEX idx_options_cache_fetched ON options_chain_cache(fetched_at DESC);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS options_chain_cache CASCADE;")
    op.execute("DROP TABLE IF EXISTS performance_reports CASCADE;")
    op.execute("DROP TABLE IF EXISTS risk_snapshots CASCADE;")
    op.execute("DROP TABLE IF EXISTS monte_carlo_results CASCADE;")
    op.execute("DROP TABLE IF EXISTS paper_trading_sessions CASCADE;")
    op.execute("DROP TABLE IF EXISTS walk_forward_results CASCADE;")
    op.execute("DROP TABLE IF EXISTS backtest_results CASCADE;")

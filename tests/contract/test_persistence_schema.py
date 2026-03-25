"""Contract tests for Sprint 7: Persistence + Schema.

Verifies: signals_log, regime_log, daily_snapshots, pipeline_status tables
exist in init.sql with correct columns, hypertable config, and retention.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INIT_SQL = REPO_ROOT / "infrastructure" / "timescaledb" / "init.sql"


class TestSignalsLogTable:
    """Verify analytics.signals_log hypertable."""

    def setup_method(self):
        self.sql = INIT_SQL.read_text()

    def test_table_exists(self):
        assert "signals_log" in self.sql

    def test_in_analytics_schema(self):
        assert "analytics.signals_log" in self.sql

    def test_is_hypertable(self):
        idx = self.sql.find("signals_log")
        block = self.sql[idx:idx + 1200]
        assert "create_hypertable" in block

    def test_has_required_columns(self):
        idx = self.sql.find("analytics.signals_log")
        block = self.sql[idx:idx + 800]
        for col in ["ts", "strategy_id", "symbol", "signal_type",
                     "confidence", "ml_score", "regime", "order_generated",
                     "reject_reason", "decision_context"]:
            assert col in block, f"signals_log missing column: {col}"

    def test_no_retention_policy(self):
        """signals_log must NOT have a DROP retention policy (SEBI compliance)."""
        import re
        match = re.search(r"add_retention_policy\(\s*'analytics\.signals_log'", self.sql)
        assert match is None, (
            "signals_log has a DROP retention policy — SEBI requires indefinite "
            "retention of algo trading audit trails"
        )

    def test_has_strategy_index(self):
        assert "idx_signals_log_strategy" in self.sql


class TestRegimeLogTable:
    """Verify market_data.regime_log hypertable."""

    def setup_method(self):
        self.sql = INIT_SQL.read_text()

    def test_table_exists(self):
        assert "regime_log" in self.sql

    def test_in_market_data_schema(self):
        assert "market_data.regime_log" in self.sql

    def test_is_hypertable(self):
        idx = self.sql.find("regime_log")
        block = self.sql[idx:idx + 800]
        assert "create_hypertable" in block

    def test_has_required_columns(self):
        idx = self.sql.find("market_data.regime_log")
        block = self.sql[idx:idx + 500]
        for col in ["ts", "regime", "confidence", "hurst_exponent", "transition_from"]:
            assert col in block, f"regime_log missing column: {col}"


class TestDailySnapshotsTable:
    """Verify analytics.daily_snapshots table."""

    def setup_method(self):
        self.sql = INIT_SQL.read_text()

    def test_table_exists(self):
        assert "daily_snapshots" in self.sql

    def test_in_analytics_schema(self):
        assert "analytics.daily_snapshots" in self.sql

    def test_has_required_columns(self):
        idx = self.sql.find("analytics.daily_snapshots")
        block = self.sql[idx:idx + 600]
        for col in ["date", "portfolio_value", "realized_pnl", "positions",
                     "strategy_metrics", "risk_metrics", "regime"]:
            assert col in block, f"daily_snapshots missing column: {col}"

    def test_primary_key_is_date(self):
        idx = self.sql.find("analytics.daily_snapshots")
        block = self.sql[idx:idx + 600]
        assert "PRIMARY KEY (date)" in block


class TestPipelineStatusTable:
    """Verify public.pipeline_status table."""

    def setup_method(self):
        self.sql = INIT_SQL.read_text()

    def test_table_exists(self):
        assert "pipeline_status" in self.sql

    def test_has_required_columns(self):
        idx = self.sql.find("pipeline_status")
        block = self.sql[idx:idx + 600]
        for col in ["task_name", "status", "started_at", "completed_at",
                     "duration_ms", "error_message", "result_summary"]:
            assert col in block, f"pipeline_status missing column: {col}"

    def test_has_date_index(self):
        assert "idx_pipeline_status_date" in self.sql


class TestAllSprintTablesInInitSQL:
    """Verify all Sprint 1-7 new tables are in init.sql."""

    def setup_method(self):
        self.sql = INIT_SQL.read_text()

    def test_data_sync_metadata(self):
        """Sprint 1: data_sync_metadata for gap-aware downloads."""
        assert "data_sync_metadata" in self.sql

    def test_prediction_audit(self):
        """Sprint 2: prediction_audit for ML outcome tracking."""
        assert "prediction_audit" in self.sql

    def test_signals_log(self):
        """Sprint 7: signals_log for SEBI audit trail."""
        assert "signals_log" in self.sql

    def test_regime_log(self):
        """Sprint 7: regime_log for market regime history."""
        assert "regime_log" in self.sql

    def test_daily_snapshots(self):
        """Sprint 7: daily_snapshots for EOD portfolio state."""
        assert "daily_snapshots" in self.sql

    def test_pipeline_status(self):
        """Sprint 7: pipeline_status for task execution tracking."""
        assert "pipeline_status" in self.sql

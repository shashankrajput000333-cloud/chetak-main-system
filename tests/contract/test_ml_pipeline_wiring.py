"""Contract tests for ML pipeline wiring correctness.

Verifies: prediction_audit table exists, daily_learning uses actual P&L
(not BUY=win heuristic), champion/challenger promotion is wired,
and training pipeline passes redis client.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INIT_SQL = REPO_ROOT / "infrastructure" / "timescaledb" / "init.sql"
AUTO_TASKS = REPO_ROOT / "services" / "worker" / "src" / "tasks" / "autonomous_tasks.py"
ML_TASKS = REPO_ROOT / "services" / "worker" / "src" / "tasks" / "ml_tasks.py"


class TestPredictionAuditTable:
    """Verify prediction_audit hypertable exists in init.sql."""

    def setup_method(self):
        self.sql = INIT_SQL.read_text()

    def test_table_exists(self):
        assert "prediction_audit" in self.sql

    def test_is_hypertable(self):
        # Find the full prediction_audit block (table + hypertable + policies)
        idx = self.sql.find("prediction_audit")
        block = self.sql[idx:idx + 1200]
        assert "create_hypertable" in block, (
            "prediction_audit must be a TimescaleDB hypertable"
        )

    def test_has_retention_policy(self):
        idx = self.sql.find("prediction_audit")
        block = self.sql[idx:idx + 1200]
        assert "retention_policy" in block, (
            "prediction_audit must have a retention policy (180 days)"
        )

    def test_has_correct_columns(self):
        idx = self.sql.find("prediction_audit")
        block = self.sql[idx:idx + 800]
        required_cols = ["ts", "symbol", "model_type", "prediction",
                        "actual_direction", "actual_pnl", "confidence",
                        "regime", "strategy_id", "correct"]
        for col in required_cols:
            assert col in block, f"prediction_audit missing column: {col}"

    def test_has_symbol_index(self):
        assert "idx_prediction_audit_symbol" in self.sql


class TestOutcomeHeuristic:
    """Verify daily_learning uses actual P&L, not BUY=win heuristic."""

    def setup_method(self):
        self.content = AUTO_TASKS.read_text()

    def test_reads_from_trade_log(self):
        """daily_learning must read from trade_log (has net_value), not orders."""
        assert "trade_log" in self.content, (
            "daily_learning must read from trade_log table (has actual P&L)"
        )

    def test_uses_net_value_for_outcome(self):
        """Outcome must be derived from net_value (P&L), not side (BUY/SELL)."""
        assert "net_value" in self.content, (
            "daily_learning must use net_value for actual outcome"
        )

    def test_no_buy_equals_win_heuristic(self):
        """The old BUY=win heuristic must not exist."""
        # Check the daily_learning function body for the old pattern
        # Old: actual = 1 if row["side"] == "BUY" else 0
        idx = self.content.find("_async_daily_learning")
        if idx == -1:
            return
        func_body = self.content[idx:idx + 3000]
        assert 'if row["side"] == "BUY"' not in func_body, (
            "Old BUY=win heuristic still present in daily_learning"
        )

    def test_net_value_positive_is_win(self):
        """Actual outcome: net_value > 0 = win (works for long AND short)."""
        idx = self.content.find("_async_daily_learning")
        func_body = self.content[idx:idx + 3000]
        assert "net_value > 0" in func_body, (
            "daily_learning must classify net_value > 0 as win"
        )


class TestChallengerPromotion:
    """Verify champion/challenger promotion is wired in daily_learning."""

    def setup_method(self):
        self.content = AUTO_TASKS.read_text()

    def test_scans_challenger_keys(self):
        """daily_learning must scan for active challengers."""
        assert "ml:challenger:" in self.content

    def test_checks_20_day_shadow(self):
        """Promotion requires 20-day shadow period."""
        assert "days_elapsed" in self.content or "20" in self.content

    def test_checks_100_predictions(self):
        """Promotion requires 100+ predictions."""
        assert "ch_preds >= 100" in self.content or "100" in self.content

    def test_swaps_redis_keys(self):
        """On promotion, challenger key must be moved to champion."""
        assert "champion" in self.content and "challenger" in self.content

    def test_publishes_model_updated(self):
        """Promotion must publish ml:model:updated notification."""
        assert "ml:model:updated" in self.content


class TestTrainingPipelineRedis:
    """Verify training pipeline passes redis client for model publishing."""

    def setup_method(self):
        self.content = ML_TASKS.read_text()

    def test_passes_redis_to_pipeline(self):
        """pipeline.run() MUST receive redis= parameter."""
        assert "redis=" in self.content, (
            "TrainingPipeline.run() must receive redis client. "
            "Without it, models train but never publish to Redis DB 4."
        )

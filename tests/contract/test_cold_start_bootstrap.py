"""Contract tests for cold-start bootstrap task.

Verifies the cold_start_bootstrap task exists, runs steps in the correct
dependency order (download → ML → backtest → autopilot), and is routed
to the correct Celery queue.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
READINESS = REPO_ROOT / "services" / "worker" / "src" / "tasks" / "platform_readiness.py"
CELERY_APP = REPO_ROOT / "services" / "worker" / "src" / "celery_app.py"


class TestColdStartBootstrapExists:
    """Verify cold_start_bootstrap task is defined and registered."""

    def setup_method(self):
        self.content = READINESS.read_text()

    def test_task_defined(self):
        assert "cold_start_bootstrap" in self.content

    def test_is_celery_task(self):
        assert 'name="worker.cold_start_bootstrap"' in self.content

    def test_accepts_years_param(self):
        idx = self.content.find("cold_start_bootstrap")
        block = self.content[idx:idx + 200]
        assert "years" in block


class TestColdStartStepOrder:
    """Verify steps execute in correct dependency order."""

    def setup_method(self):
        self.content = READINESS.read_text()
        # Find the cold_start_bootstrap function body
        idx = self.content.find("def cold_start_bootstrap")
        self.func_body = self.content[idx:idx + 5000]

    def test_step1_is_download(self):
        """First step must be historical data download."""
        idx1 = self.func_body.find("Step 1")
        assert idx1 > 0
        step1_block = self.func_body[idx1:idx1 + 300]
        assert "download" in step1_block.lower() or "bulk_historical" in step1_block

    def test_step2_is_ml_ready(self):
        """Second step must be ML readiness (after download completes)."""
        idx2 = self.func_body.find("Step 2")
        assert idx2 > 0
        step2_block = self.func_body[idx2:idx2 + 300]
        assert "ml" in step2_block.lower() or "ensure" in step2_block.lower()

    def test_step3_is_backtest(self):
        """Third step must be auto-backtest (needs ML models)."""
        idx3 = self.func_body.find("Step 3")
        assert idx3 > 0
        step3_block = self.func_body[idx3:idx3 + 300]
        assert "backtest" in step3_block.lower()

    def test_step4_is_autopilot(self):
        """Fourth step must be autopilot (needs backtest results)."""
        idx4 = self.func_body.find("Step 4")
        assert idx4 > 0
        step4_block = self.func_body[idx4:idx4 + 300]
        assert "autopilot" in step4_block.lower()

    def test_steps_are_sequential(self):
        """Steps 1-4 must appear in order (not parallel)."""
        idx1 = self.func_body.find("Step 1/4")
        idx2 = self.func_body.find("Step 2/4")
        idx3 = self.func_body.find("Step 3/4")
        idx4 = self.func_body.find("Step 4/4")
        assert idx1 < idx2 < idx3 < idx4, "Steps must be sequential"

    def test_download_before_ml(self):
        """Download must complete before ML readiness runs."""
        dl_idx = self.func_body.find("bulk_historical_download")
        ml_idx = self.func_body.find("_async_ensure_ml_ready")
        assert dl_idx < ml_idx, "Download must come before ML training"


class TestColdStartRouting:
    """Verify cold_start_bootstrap is routed to data queue."""

    def setup_method(self):
        self.content = CELERY_APP.read_text()

    def test_routed_to_data_queue(self):
        assert "cold_start_bootstrap" in self.content
        idx = self.content.find("cold_start_bootstrap")
        block = self.content[idx:idx + 100]
        assert "data" in block


class TestColdStartPublishesStatus:
    """Verify cold-start result is published to Redis for monitoring."""

    def setup_method(self):
        self.content = READINESS.read_text()

    def test_publishes_to_redis(self):
        idx = self.content.find("cold_start_bootstrap")
        block = self.content[idx:idx + 5000]
        assert "platform:cold_start:result" in block

    def test_tracks_step_results(self):
        idx = self.content.find("cold_start_bootstrap")
        block = self.content[idx:idx + 5000]
        assert "steps" in block
        assert "completed" in block

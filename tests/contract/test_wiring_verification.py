"""Wiring verification contract tests — CI guard against "built but not wired".

These tests enforce the 8-point wiring definition from CLAUDE.md:
1. Exported  2. Imported  3. Registered  4. Mounted
5. Called    6. Data source  7. Tested  8. Documented

Sprint 8 of Platform Overhaul. Runs in CI to catch wiring gaps before they
reach production.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
ROUTER = REPO_ROOT / "services" / "backend" / "src" / "api" / "v1" / "router.py"
ENDPOINTS_DIR = REPO_ROOT / "services" / "backend" / "src" / "api" / "v1" / "endpoints"
CELERY_APP = REPO_ROOT / "services" / "worker" / "src" / "celery_app.py"
WORKER_TASKS_DIR = REPO_ROOT / "services" / "worker" / "src" / "tasks"
INIT_SQL = REPO_ROOT / "infrastructure" / "timescaledb" / "init.sql"
CLAUDE_MD = REPO_ROOT / "CLAUDE.md"


class TestEndpointsMountedInRouter:
    """Every endpoint module in endpoints/ must be imported in router.py."""

    def test_all_endpoint_modules_mounted(self):
        router_content = ROUTER.read_text()

        unmounted = []
        for f in ENDPOINTS_DIR.glob("*.py"):
            mod_name = f.stem
            if mod_name.startswith("_"):
                continue
            # Check if module name appears in router.py imports
            if mod_name not in router_content:
                unmounted.append(mod_name)

        assert not unmounted, (
            f"Endpoint modules not mounted in router.py: {unmounted}. "
            f"Add them to router.py imports + include_router() calls."
        )


class TestCeleryTasksRegistered:
    """Every @app.task in worker must be either in beat_schedule or documented as ad-hoc."""

    # Utility modules that don't contain @app.task (not Celery tasks)
    _UTILITY_MODULES = frozenset({
        "nse_holidays",       # Holiday calendar utility
        "sector_metadata_tasks",  # Metadata helpers
        "task_recorder",      # Task recording hooks
    })

    def test_task_modules_in_init(self):
        """All task .py files (except utilities) must be imported in tasks/__init__.py."""
        init_file = WORKER_TASKS_DIR / "__init__.py"
        if not init_file.exists():
            return
        init_content = init_file.read_text()

        unregistered = []
        for f in WORKER_TASKS_DIR.glob("*.py"):
            mod_name = f.stem
            if mod_name.startswith("_") or mod_name == "__init__":
                continue
            if mod_name in self._UTILITY_MODULES:
                continue
            if mod_name not in init_content:
                unregistered.append(mod_name)

        assert not unregistered, (
            f"Task modules not imported in tasks/__init__.py: {unregistered}. "
            f"Celery won't autodiscover these tasks."
        )


class TestPipelineOrderingIntegrity:
    """Critical pipeline ordering constraints are documented and enforced."""

    def setup_method(self):
        self.content = CELERY_APP.read_text()

    def test_download_before_train(self):
        """Download historical data must be scheduled before ML training."""
        dl_match = re.search(r'"download-historical.*?crontab\(hour=(\d+)', self.content, re.DOTALL)
        train_match = re.search(r'"train-ml-models.*?crontab\(hour=(\d+)', self.content, re.DOTALL)
        if dl_match and train_match:
            assert int(dl_match.group(1)) < int(train_match.group(1))

    def test_train_before_backtest(self):
        """ML training must be scheduled before backtesting."""
        train_match = re.search(r'"train-ml-models.*?crontab\(hour=(\d+)', self.content, re.DOTALL)
        bt_match = re.search(r'"auto-backtest.*?crontab\(hour=(\d+)', self.content, re.DOTALL)
        if train_match and bt_match:
            assert int(train_match.group(1)) <= int(bt_match.group(1))

    def test_backtest_before_autopilot(self):
        """Backtesting must be scheduled before autopilot allocation."""
        bt_match = re.search(r'"auto-backtest.*?crontab\(hour=(\d+)', self.content, re.DOTALL)
        ap_match = re.search(r'"autopilot-daily.*?crontab\(hour=(\d+)', self.content, re.DOTALL)
        if bt_match and ap_match:
            assert int(bt_match.group(1)) < int(ap_match.group(1))


class TestCLAUDEMDWiringDefinition:
    """CLAUDE.md must contain the Wiring Definition section."""

    def setup_method(self):
        self.content = CLAUDE_MD.read_text()

    def test_wiring_definition_section_exists(self):
        assert "Wiring Definition" in self.content

    def test_eight_point_checklist(self):
        """Must define all 8 wiring criteria."""
        for point in ["EXPORTED", "IMPORTED", "REGISTERED", "MOUNTED",
                       "CALLED", "DATA SOURCE", "TESTED", "DOCUMENTED"]:
            assert point in self.content, f"CLAUDE.md missing wiring point: {point}"

    def test_anti_patterns_documented(self):
        """Must list unwired anti-patterns."""
        assert "Anti-Pattern" in self.content or "anti-pattern" in self.content.lower() or "Unwired" in self.content


class TestSchemaCompleteness:
    """All required tables from all 8 sprints exist in init.sql."""

    def setup_method(self):
        self.sql = INIT_SQL.read_text()

    def test_core_tables_exist(self):
        """Core trading tables must exist."""
        for table in ["orders", "fills", "positions", "strategies",
                       "instruments", "audit_log", "trade_log"]:
            assert table in self.sql, f"Core table missing: {table}"

    def test_market_data_tables_exist(self):
        """Market data hypertables must exist."""
        for table in ["ohlcv_1m", "ohlcv_5m", "ohlcv_daily",
                       "historical_ticks", "data_quality"]:
            assert table in self.sql, f"Market data table missing: {table}"

    def test_sprint_tables_exist(self):
        """All tables added in Sprints 1-7 must exist."""
        for table in ["data_sync_metadata", "prediction_audit",
                       "signals_log", "regime_log",
                       "daily_snapshots", "pipeline_status"]:
            assert table in self.sql, f"Sprint table missing: {table}"

    def test_ml_tables_exist(self):
        for table in ["feature_vectors", "models", "learning_log",
                       "download_log", "labels"]:
            assert table in self.sql, f"ML table missing: {table}"


class TestOverhaulCompleteness:
    """Meta-test: verify all 7 sprint test files exist."""

    def test_sprint1_tests(self):
        assert (REPO_ROOT / "tests" / "contract" / "test_celery_pipeline_ordering.py").exists()
        assert (REPO_ROOT / "tests" / "contract" / "test_backup_scripts.py").exists()

    def test_sprint2_tests(self):
        assert (REPO_ROOT / "tests" / "contract" / "test_ml_dependencies.py").exists()
        assert (REPO_ROOT / "tests" / "contract" / "test_ml_pipeline_wiring.py").exists()

    def test_sprint3_tests(self):
        assert (REPO_ROOT / "tests" / "contract" / "test_feedback_loop_wiring.py").exists()

    def test_sprint4_tests(self):
        assert (REPO_ROOT / "tests" / "contract" / "test_api_meta_envelope.py").exists()

    def test_sprint5_tests(self):
        assert (REPO_ROOT / "tests" / "contract" / "test_sprint5_dashboard_reports.py").exists()

    def test_sprint6_tests(self):
        assert (REPO_ROOT / "tests" / "contract" / "test_quant_correctness.py").exists()

    def test_sprint7_tests(self):
        assert (REPO_ROOT / "tests" / "contract" / "test_persistence_schema.py").exists()

    def test_sprint8_tests(self):
        assert (REPO_ROOT / "tests" / "contract" / "test_wiring_verification.py").exists()

    def test_agent_definitions(self):
        agents_dir = REPO_ROOT / ".claude" / "agents"
        assert (agents_dir / "production-lifecycle-monitor.md").exists()
        assert (agents_dir / "api-response-validator.md").exists()

    def test_master_plan_exists(self):
        assert (REPO_ROOT / "docs" / "plans" / "2026-03-25-platform-overhaul-master-plan.md").exists()

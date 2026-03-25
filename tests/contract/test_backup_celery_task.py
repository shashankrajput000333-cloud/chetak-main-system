"""Contract tests for automated backup Celery task.

Verifies backup_database task exists, is scheduled at 03:00 IST in Beat,
has retention cleanup, and generates sync metadata.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
MAINTENANCE = REPO_ROOT / "services" / "worker" / "src" / "tasks" / "maintenance_tasks.py"
CELERY_APP = REPO_ROOT / "services" / "worker" / "src" / "celery_app.py"


class TestBackupTaskExists:
    def setup_method(self):
        self.content = MAINTENANCE.read_text()

    def test_task_defined(self):
        assert "backup_database" in self.content

    def test_is_celery_task(self):
        assert 'name="worker.backup_database"' in self.content

    def test_accepts_retention_days(self):
        idx = self.content.find("backup_database")
        block = self.content[idx:idx + 200]
        assert "retention_days" in block

    def test_uses_pg_dump(self):
        assert "pg_dump" in self.content

    def test_generates_sync_metadata(self):
        assert "sync_status" in self.content

    def test_has_retention_cleanup(self):
        idx = self.content.find("backup_database")
        block = self.content[idx:idx + 5000]
        assert "deleted" in block or "unlink" in block

    def test_creates_backup_dir(self):
        assert "/backups/daily" in self.content


class TestBackupScheduled:
    def setup_method(self):
        self.content = CELERY_APP.read_text()

    def test_in_beat_schedule(self):
        assert "backup-database-daily" in self.content

    def test_scheduled_at_0300(self):
        match = re.search(
            r'"backup-database-daily".*?crontab\(hour=(\d+)',
            self.content, re.DOTALL,
        )
        assert match is not None
        assert int(match.group(1)) == 3, "Backup must run at 03:00 IST"

    def test_runs_before_cleanup(self):
        """Backup at 03:00 must complete before cleanup at 03:30."""
        backup_match = re.search(r'"backup-database.*?hour=(\d+).*?minute=(\d+)', self.content, re.DOTALL)
        cleanup_match = re.search(r'"cleanup-old-data.*?hour=(\d+).*?minute=(\d+)', self.content, re.DOTALL)
        if backup_match and cleanup_match:
            b_time = (int(backup_match.group(1)), int(backup_match.group(2)))
            c_time = (int(cleanup_match.group(1)), int(cleanup_match.group(2)))
            assert b_time < c_time, "Backup must run before cleanup"

    def test_routed_to_maintenance_queue(self):
        """backup_database must be in task_routes pointing to maintenance queue."""
        assert "backup_database" in self.content
        # Check task_routes section (not beat_schedule)
        routes_idx = self.content.find("task_routes")
        if routes_idx > 0:
            routes_block = self.content[routes_idx:routes_idx + 4000]
            assert "backup_database" in routes_block
            backup_idx = routes_block.find("backup_database")
            line = routes_block[backup_idx:backup_idx + 100]
            assert "maintenance" in line

    def test_retention_30_days(self):
        match = re.search(
            r'"backup-database.*?"retention_days":\s*(\d+)',
            self.content, re.DOTALL,
        )
        assert match is not None
        assert int(match.group(1)) == 30


class TestRetentionPolicies:
    """Verify OHLCV data is NEVER deleted (quant system requirement)."""

    def setup_method(self):
        from pathlib import Path
        self.sql = Path(REPO_ROOT / "infrastructure" / "timescaledb" / "init.sql").read_text()

    def test_no_ohlcv_retention_policy(self):
        """OHLCV tables must NOT have drop retention — only compression."""
        import re as _re
        for table in ["ohlcv_1m", "ohlcv_5m", "ohlcv_15m", "ohlcv_30m", "ohlcv_1h", "ohlcv_daily"]:
            # Check for add_retention_policy specifically naming this OHLCV table
            pattern = rf"add_retention_policy\(\s*'market_data\.{table}'"
            match = _re.search(pattern, self.sql)
            assert match is None, f"OHLCV table {table} has a DROP retention policy — quant systems NEVER delete historical data"

    def test_historical_ticks_retained_2_years(self):
        """Raw ticks kept 2 years (730 days), not 90."""
        # Find the retention_policy for historical_ticks specifically
        import re as _re
        match = _re.search(
            r"add_retention_policy\(\s*'market_data\.historical_ticks'.*?'(\d+) days'",
            self.sql, _re.DOTALL,
        )
        assert match is not None, "historical_ticks must have a retention policy"
        days = int(match.group(1))
        assert days >= 730, f"historical_ticks retention is {days} days, must be >= 730 (2 years)"

    def test_feature_vectors_retained_2_years(self):
        idx = self.sql.find("feature_vectors")
        block = self.sql[idx:idx + 1000]
        assert "730 days" in block, "feature_vectors must retain 730 days (2 years)"

    def test_signals_log_no_retention(self):
        """signals_log must NEVER be deleted (SEBI compliance)."""
        # Ensure no drop_after for signals_log
        idx = self.sql.find("signals_log")
        # Look forward for retention_policy referencing signals_log
        remaining = self.sql[idx:]
        next_retention = remaining.find("add_retention_policy")
        if next_retention > 0:
            # Check it's not for signals_log
            block = remaining[next_retention:next_retention + 200]
            assert "signals_log" not in block, "signals_log must NOT have a DROP retention policy (SEBI compliance)"

    def test_backup_preserves_weekly_fulls(self):
        """Weekly full backups must never be deleted by cleanup."""
        content = Path(REPO_ROOT / "services" / "worker" / "src" / "tasks" / "maintenance_tasks.py").read_text()
        assert "weekly" in content, "Backup task must tag weekly full backups"
        assert "NEVER delete" in content.lower() or "never delete" in content.lower() or "Weekly fulls retained" in content

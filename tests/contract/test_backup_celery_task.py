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

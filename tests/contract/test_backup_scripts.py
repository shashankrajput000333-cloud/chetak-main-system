"""Contract tests for backup and restore scripts.

Verifies scripts exist, are well-formed, support dry-run mode, and
reference the correct container/DB names matching docker-compose.yml.
"""
from __future__ import annotations

import platform
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
BACKUP_SCRIPT = SCRIPTS_DIR / "backup-daily.sh"
RESTORE_SCRIPT = SCRIPTS_DIR / "restore-from-backup.sh"


class TestBackupScriptExists:
    def test_backup_script_exists(self):
        assert BACKUP_SCRIPT.exists(), "scripts/backup-daily.sh missing"

    def test_restore_script_exists(self):
        assert RESTORE_SCRIPT.exists(), "scripts/restore-from-backup.sh missing"

    def test_backup_has_shebang(self):
        first_line = BACKUP_SCRIPT.read_text().split("\n")[0]
        assert first_line.startswith("#!/bin/bash"), "backup script missing shebang"

    def test_restore_has_shebang(self):
        first_line = RESTORE_SCRIPT.read_text().split("\n")[0]
        assert first_line.startswith("#!/bin/bash"), "restore script missing shebang"


class TestBackupScriptContent:
    def setup_method(self):
        self.content = BACKUP_SCRIPT.read_text()

    def test_uses_correct_container_name(self):
        assert "chetak-vault" in self.content, (
            "backup script must use chetak-vault container"
        )

    def test_uses_correct_db_name(self):
        assert "trading_db" in self.content

    def test_uses_correct_db_user(self):
        assert "chetak" in self.content

    def test_uses_pg_dump(self):
        assert "pg_dump" in self.content, "backup script must use pg_dump"

    def test_uses_custom_format(self):
        assert "--format=custom" in self.content, (
            "pg_dump must use custom format for selective restore"
        )

    def test_generates_sync_metadata(self):
        assert "sync_status" in self.content, (
            "backup script must generate sync_status.json"
        )

    def test_has_retention_cleanup(self):
        assert "RETENTION_DAYS" in self.content
        assert "-mtime" in self.content or "-delete" in self.content

    def test_supports_dry_run(self):
        assert "--dry-run" in self.content, "backup must support --dry-run flag"

    @pytest.mark.skipif(
        platform.system() == "Windows",
        reason="bash subprocess path resolution broken on Windows",
    )
    def test_dry_run_exits_cleanly(self):
        """Dry run should print commands without executing anything."""
        result = subprocess.run(
            ["bash", str(BACKUP_SCRIPT), "--dry-run"],
            capture_output=True, text=True, timeout=10,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert "DRY RUN" in result.stdout
        assert "pg_dump" in result.stdout


class TestRestoreScriptContent:
    def setup_method(self):
        self.content = RESTORE_SCRIPT.read_text()

    def test_uses_correct_container_name(self):
        assert "chetak-vault" in self.content

    def test_uses_pg_restore(self):
        assert "pg_restore" in self.content

    def test_has_confirmation_prompt(self):
        """Restore must require explicit confirmation (destructive op)."""
        assert "RESTORE" in self.content
        assert "confirm" in self.content.lower() or "Confirm" in self.content

    def test_supports_verify_only(self):
        assert "--verify-only" in self.content

    def test_supports_dry_run(self):
        assert "--dry-run" in self.content

    def test_shows_post_restore_verification(self):
        """After restore, script must show row counts for verification."""
        assert "n_live_tup" in self.content or "row" in self.content.lower()

    def test_compares_with_sync_status(self):
        """Script should compare restored data against sync_status.json."""
        assert "sync_status" in self.content

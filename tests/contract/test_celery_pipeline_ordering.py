"""Contract tests for Celery Beat pipeline task ordering.

Verifies the critical dependency chain:
  download (16:00) -> reconcile (16:30) -> ML train (17:00)
  -> backtest (17:30) -> autopilot (18:00)

Prevents the bug found in 2026-03-25 audit where ML training ran at 16:00
(BEFORE download at 16:30), so training always had stale data.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CELERY_APP = REPO_ROOT / "services" / "worker" / "src" / "celery_app.py"


def _extract_beat_schedule_times() -> dict[str, tuple[int, int]]:
    """Parse crontab(hour=H, minute=M) for each beat_schedule entry."""
    content = CELERY_APP.read_text()
    results = {}
    # Find task name and its crontab
    task_pattern = re.compile(
        r'"([\w-]+)":\s*\{[^}]*"task":\s*"([\w.]+)"[^}]*'
        r'crontab\(hour=(\d+),\s*minute=(\d+)',
        re.DOTALL,
    )
    for m in task_pattern.finditer(content):
        sched_name, task_name, hour, minute = m.groups()
        results[sched_name] = (int(hour), int(minute))
    return results


class TestPipelineOrdering:
    """Verify download → train → backtest → autopilot time ordering."""

    def setup_method(self):
        self.times = _extract_beat_schedule_times()

    def test_download_before_ml_train(self):
        """Historical download MUST complete before ML training starts."""
        dl = self.times.get("download-historical-daily")
        train = self.times.get("train-ml-models-daily")
        assert dl is not None, "download-historical-daily not found in beat_schedule"
        assert train is not None, "train-ml-models-daily not found in beat_schedule"
        assert (dl[0], dl[1]) < (train[0], train[1]), (
            f"download ({dl[0]:02d}:{dl[1]:02d}) must run before "
            f"train ({train[0]:02d}:{train[1]:02d})"
        )

    def test_train_before_backtest(self):
        """ML training MUST complete before backtesting starts."""
        train = self.times.get("train-ml-models-daily")
        bt = self.times.get("auto-backtest-daily")
        assert train is not None, "train-ml-models-daily not found"
        assert bt is not None, "auto-backtest-daily not found"
        assert (train[0], train[1]) < (bt[0], bt[1]), (
            f"train ({train[0]:02d}:{train[1]:02d}) must run before "
            f"backtest ({bt[0]:02d}:{bt[1]:02d})"
        )

    def test_backtest_before_autopilot(self):
        """Backtesting MUST complete before autopilot allocates capital."""
        bt = self.times.get("auto-backtest-daily")
        ap = self.times.get("autopilot-daily")
        assert bt is not None, "auto-backtest-daily not found"
        assert ap is not None, "autopilot-daily not found"
        assert (bt[0], bt[1]) < (ap[0], ap[1]), (
            f"backtest ({bt[0]:02d}:{bt[1]:02d}) must run before "
            f"autopilot ({ap[0]:02d}:{ap[1]:02d})"
        )

    def test_download_before_gap_detection(self):
        """Gap detection runs after download (needs fresh data to compare)."""
        dl = self.times.get("download-historical-daily")
        gaps = self.times.get("detect-data-gaps-daily")
        if dl and gaps:
            assert (dl[0], dl[1]) < (gaps[0], gaps[1])

    def test_reconcile_before_train(self):
        """Candle reconciliation runs after download, before training."""
        recon = self.times.get("reconcile-candles-daily")
        train = self.times.get("train-ml-models-daily")
        if recon and train:
            assert (recon[0], recon[1]) < (train[0], train[1])


class TestBulkDownloadConfig:
    """Verify bulk_historical_download uses years=10."""

    def test_bulk_download_years_is_10(self):
        """Bulk download must fetch 10 years for full Nifty 200 history."""
        content = CELERY_APP.read_text()
        match = re.search(
            r'"bulk-historical-download".*?"years":\s*(\d+)',
            content,
            re.DOTALL,
        )
        assert match is not None, "bulk-historical-download not found in beat_schedule"
        years = int(match.group(1))
        assert years == 10, f"bulk_historical_download uses years={years}, must be 10"

    def test_bulk_download_source_is_yahoo(self):
        """Bulk download must use yahoo source (not broker API)."""
        content = CELERY_APP.read_text()
        match = re.search(
            r'"bulk-historical-download".*?"source":\s*"(\w+)"',
            content,
            re.DOTALL,
        )
        assert match is not None
        assert match.group(1) == "yahoo"


class TestDataSyncMetadataSchema:
    """Verify data_sync_metadata table exists in init.sql."""

    def test_table_defined_in_init_sql(self):
        init_sql = REPO_ROOT / "infrastructure" / "timescaledb" / "init.sql"
        content = init_sql.read_text()
        assert "data_sync_metadata" in content, (
            "market_data.data_sync_metadata table not found in init.sql"
        )

    def test_has_primary_key(self):
        init_sql = REPO_ROOT / "infrastructure" / "timescaledb" / "init.sql"
        content = init_sql.read_text()
        # Find the CREATE TABLE block
        idx = content.find("data_sync_metadata")
        block = content[idx:idx + 600]
        assert "PRIMARY KEY (symbol, resolution)" in block

    def test_has_checksum_column(self):
        init_sql = REPO_ROOT / "infrastructure" / "timescaledb" / "init.sql"
        content = init_sql.read_text()
        idx = content.find("data_sync_metadata")
        block = content[idx:idx + 600]
        assert "checksum" in block

    def test_has_stale_index(self):
        init_sql = REPO_ROOT / "infrastructure" / "timescaledb" / "init.sql"
        content = init_sql.read_text()
        assert "idx_sync_stale" in content

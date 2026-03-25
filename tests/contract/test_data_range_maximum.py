"""Contract tests for maximum data range.

Verifies: Yahoo backfill starts from 1996 (30 years, not 10),
data range never shrinks (no sliding window), and data_sync_metadata
uses LEAST/GREATEST to preserve range boundaries.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
HIST_DATA = REPO_ROOT / "services" / "worker" / "src" / "tasks" / "historical_data.py"
AUTO_TASKS = REPO_ROOT / "services" / "worker" / "src" / "tasks" / "autonomous_tasks.py"


class TestYahooBackfillDate:
    """Yahoo Finance min date must be 1996, not 2016."""

    def setup_method(self):
        self.content = HIST_DATA.read_text()

    def test_yahoo_min_date_is_1996(self):
        match = re.search(r'"yahoo":\s*_date_type\((\d+)', self.content)
        assert match is not None, "Yahoo min backfill date not found"
        year = int(match.group(1))
        assert year <= 1996, (
            f"Yahoo MIN_BACKFILL_DATE is {year}. Must be <= 1996 "
            f"(Yahoo has 30 years of NSE data for free)"
        )

    def test_not_2016(self):
        """Ensure the old 2016 limit is gone."""
        match = re.search(r'"yahoo":\s*_date_type\(2016', self.content)
        assert match is None, "Yahoo still set to 2016 — must be 1996"


class TestDataRangeNeverShrinks:
    """Download start_date must use earliest possible, not sliding window."""

    def setup_method(self):
        self.content = AUTO_TASKS.read_text()

    def test_uses_min_not_sliding(self):
        """Must use min(computed, MIN_BACKFILL_DATE) not just computed."""
        # Search the def bulk_historical_download function body (starts around line 320)
        idx = self.content.find("def bulk_historical_download")
        block = self.content[idx:idx + 3000]
        assert "min(" in block.lower() or "min_date" in block, (
            "bulk_historical_download must use min(computed_start, min_date) "
            "to prevent sliding window that loses old data"
        )

    def test_comment_warns_about_sliding_window(self):
        """Code must warn about the sliding window anti-pattern."""
        idx = self.content.find("def bulk_historical_download")
        block = self.content[idx:idx + 3000]
        assert "sliding" in block.lower() or "NEVER shrink" in block or "never lose" in block.lower(), (
            "Must document that sliding windows lose old data"
        )


class TestSyncMetadataPreservesRange:
    """data_sync_metadata upsert must use LEAST/GREATEST."""

    def setup_method(self):
        self.content = AUTO_TASKS.read_text()

    def test_uses_least_for_first_date(self):
        assert "LEAST" in self.content, (
            "data_sync_metadata upsert must use LEAST for first_date "
            "(keeps earliest date, never shrinks)"
        )

    def test_uses_greatest_for_last_date(self):
        assert "GREATEST" in self.content, (
            "data_sync_metadata upsert must use GREATEST for last_date "
            "(keeps latest date, always expands)"
        )

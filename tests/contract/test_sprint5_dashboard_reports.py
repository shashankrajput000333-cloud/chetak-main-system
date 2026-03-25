"""Contract tests for Sprint 5: Dashboard + Reports.

Verifies: daily report endpoint exists, Activity page uses real events
(not hardcoded demo data), and useActivity hook exists.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
REPORTING = REPO_ROOT / "services" / "backend" / "src" / "api" / "v1" / "endpoints" / "reporting.py"
ACTIVITY = REPO_ROOT / "services" / "frontend" / "src" / "pages" / "Activity.tsx"
USE_ACTIVITY = REPO_ROOT / "services" / "frontend" / "src" / "hooks" / "queries" / "useActivity.ts"
NARRATIVE = REPO_ROOT / "services" / "worker" / "src" / "tasks" / "daily_narrative.py"


class TestDailyReportEndpoint:
    """Verify GET /reports/daily endpoint exists."""

    def setup_method(self):
        self.content = REPORTING.read_text()

    def test_daily_endpoint_defined(self):
        assert "/daily" in self.content

    def test_returns_structured_json(self):
        assert "DailyReportResponse" in self.content

    def test_accepts_date_parameter(self):
        assert "date" in self.content

    def test_includes_meta(self):
        assert "build_response_meta" in self.content

    def test_queries_fills_table(self):
        """Must read from DB fills table (persistent, not Redis)."""
        assert "fills" in self.content

    def test_includes_strategy_breakdown(self):
        assert "strategies" in self.content


class TestDailyNarrativeJSON:
    """Verify worker has JSON builder for reports."""

    def setup_method(self):
        self.content = NARRATIVE.read_text()

    def test_json_builder_exists(self):
        assert "_build_narrative_json" in self.content

    def test_returns_dict(self):
        idx = self.content.find("_build_narrative_json")
        block = self.content[idx:idx + 200]
        assert "-> dict" in block

    def test_includes_pnl(self):
        idx = self.content.find("_build_narrative_json")
        block = self.content[idx:idx + 3000]
        assert "day_pnl" in block

    def test_includes_strategies(self):
        idx = self.content.find("_build_narrative_json")
        block = self.content[idx:idx + 3000]
        assert "strategy_name" in block


class TestActivityPageRealEvents:
    """Verify Activity page uses real events from API, not hardcoded demo data."""

    def setup_method(self):
        self.content = ACTIVITY.read_text()

    def test_imports_use_activity_events(self):
        """Must import the real events hook."""
        assert "useActivityEvents" in self.content

    def test_demo_events_only_as_fallback(self):
        """DEMO_EVENTS should only appear as const definition + fallback, not in active JSX."""
        lines = self.content.split("\n")
        demo_usages = [
            i for i, line in enumerate(lines, 1)
            if "DEMO_EVENTS" in line
            and "const DEMO_EVENTS" not in line
            and "DEMO_EVENTS;" not in line  # fallback assignment
        ]
        # Only the fallback line should reference DEMO_EVENTS
        assert len(demo_usages) <= 1, (
            f"DEMO_EVENTS used in {len(demo_usages)} places besides definition. "
            f"Should only be fallback. Lines: {demo_usages}"
        )

    def test_events_variable_used_in_jsx(self):
        """Active code must use EVENTS (from hook), not DEMO_EVENTS."""
        assert "events={EVENTS}" in self.content

    def test_live_events_fetched(self):
        """Must call useActivityEvents hook."""
        assert "useActivityEvents" in self.content


class TestUseActivityHook:
    """Verify useActivity.ts hook exists and fetches from audit-log API."""

    def test_hook_file_exists(self):
        assert USE_ACTIVITY.exists()

    def setup_method(self):
        self.content = USE_ACTIVITY.read_text()

    def test_exports_use_activity_events(self):
        assert "useActivityEvents" in self.content

    def test_fetches_from_audit_log(self):
        assert "audit-log" in self.content

    def test_has_refetch_interval(self):
        assert "refetchInterval" in self.content

    def test_maps_to_activity_event_format(self):
        assert "ActivityEvent" in self.content

# services/worker/tests/test_market_hours.py
"""Tests for market-hours guard and NSE holiday detection.

Uses importlib to load nse_holidays directly, bypassing src/tasks/__init__.py
which triggers Celery imports (not installed in dev env).
"""
from __future__ import annotations

import importlib.util
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))


def _load_nse_holidays():
    """Load nse_holidays module directly, bypassing Celery-dependent __init__.py."""
    mod_path = Path(__file__).parent.parent / "src" / "tasks" / "nse_holidays.py"
    spec = importlib.util.spec_from_file_location("nse_holidays", mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["nse_holidays"] = mod
    spec.loader.exec_module(mod)
    return mod


_mod = _load_nse_holidays()
is_market_window = _mod.is_market_window
NSE_HOLIDAYS_2026 = _mod.NSE_HOLIDAYS_2026


class TestMarketWindow:
    def test_weekday_market_hours_true(self):
        """Monday 10:00 IST should be market hours."""
        dt = datetime(2026, 3, 2, 10, 0, tzinfo=IST)
        assert dt.weekday() == 0  # Monday
        assert is_market_window(dt) is True

    def test_weekend_false(self):
        """Saturday should not be market hours."""
        sat = datetime(2026, 2, 28, 10, 0, tzinfo=IST)  # Saturday
        assert sat.weekday() == 5
        assert is_market_window(sat) is False

    def test_before_market_false(self):
        """Weekday 08:00 IST is before market."""
        dt = datetime(2026, 3, 2, 8, 0, tzinfo=IST)
        assert is_market_window(dt) is False

    def test_after_market_false(self):
        """Weekday 16:30 IST is after market."""
        dt = datetime(2026, 3, 2, 16, 30, tzinfo=IST)
        assert is_market_window(dt) is False

    def test_holiday_false(self):
        """Republic Day (Jan 26) should be False."""
        dt = datetime(2026, 1, 26, 10, 0, tzinfo=IST)
        assert dt.date() in NSE_HOLIDAYS_2026
        assert is_market_window(dt) is False

    def test_9am_boundary_true(self):
        """Exactly 09:00 IST should be within window."""
        dt = datetime(2026, 3, 2, 9, 0, tzinfo=IST)
        assert is_market_window(dt) is True

    def test_16_boundary_false(self):
        """Exactly 16:00 IST should be outside window (< 16 only)."""
        dt = datetime(2026, 3, 2, 16, 0, tzinfo=IST)
        assert is_market_window(dt) is False


class TestNseHolidays:
    def test_holiday_count(self):
        """2026 calendar should have 14 weekday closures."""
        assert len(NSE_HOLIDAYS_2026) == 14

    def test_all_holidays_are_dates(self):
        """All entries should be date objects."""
        for h in NSE_HOLIDAYS_2026:
            assert isinstance(h, date)

    def test_diwali_in_holidays(self):
        """Diwali Balipratipada (Nov 10) should be in holidays."""
        assert date(2026, 11, 10) in NSE_HOLIDAYS_2026


class TestSharedPool:
    def test_get_shared_pool_is_in_db_module(self):
        """db.py must export get_shared_pool (actual pool tested in integration)."""
        source_file = Path(__file__).parent.parent / "src" / "db.py"
        source = source_file.read_text()
        assert "async def get_shared_pool" in source

    def test_shared_pool_is_singleton(self):
        """db.py must use a module-level _shared_pool variable."""
        source_file = Path(__file__).parent.parent / "src" / "db.py"
        source = source_file.read_text()
        assert "_shared_pool" in source
        assert "global _shared_pool" in source


class TestAggregationSkipsOutsideMarket:
    def test_aggregate_source_has_market_guard(self):
        """Aggregation function must check is_market_window."""
        source_file = Path(__file__).parent.parent / "src" / "tasks" / "data_tasks.py"
        source = source_file.read_text()
        assert "is_market_window" in source, "Missing market-hours guard in aggregation"

    def test_aggregate_source_uses_shared_pool(self):
        """Aggregation must use get_shared_pool, not create_worker_pool."""
        source_file = Path(__file__).parent.parent / "src" / "tasks" / "data_tasks.py"
        source = source_file.read_text()
        assert "get_shared_pool" in source, "Must use shared pool"
        assert "create_worker_pool" not in source, "Must not create new pool per invocation"

    def test_historical_data_uses_shared_pool(self):
        """historical_data.py must use get_shared_pool, not create_worker_pool."""
        source_file = Path(__file__).parent.parent / "src" / "tasks" / "historical_data.py"
        source = source_file.read_text()
        assert "get_shared_pool" in source, "Must use shared pool"
        assert "create_worker_pool" not in source, "Must not create new pool per invocation"

    def test_no_pool_close_in_data_tasks(self):
        """data_tasks.py must not close the shared pool."""
        source_file = Path(__file__).parent.parent / "src" / "tasks" / "data_tasks.py"
        source = source_file.read_text()
        assert "pool.close()" not in source, "Shared pool must not be closed"

    def test_no_pool_close_in_historical_data(self):
        """historical_data.py must not close the shared pool."""
        source_file = Path(__file__).parent.parent / "src" / "tasks" / "historical_data.py"
        source = source_file.read_text()
        assert "pool.close()" not in source, "Shared pool must not be closed"

"""Tests for startup data health check."""
from __future__ import annotations

from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock


def _make_async_cm(return_value):
    class _ACM:
        async def __aenter__(self):
            return return_value
        async def __aexit__(self, *args):
            pass
    return _ACM()


class TestRunHealthCheck:
    def test_healthy_db(self) -> None:
        """Full data returns healthy report."""
        import asyncio
        from src.data.health_check import run_health_check

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(side_effect=[
            # daily query
            {"n": 200, "latest": date(2026, 3, 9), "oldest": date(2016, 1, 4), "total": 500000},
            # intraday query
            {"n": 50, "latest": date(2026, 3, 9), "total": 1200000},
        ])

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        report = asyncio.run(run_health_check(mock_pool))

        assert report.daily_symbols == 200
        assert report.needs_backfill is False
        assert len(report.issues) == 0

    def test_needs_backfill(self) -> None:
        """Low symbol count triggers needs_backfill."""
        import asyncio
        from src.data.health_check import run_health_check

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(side_effect=[
            {"n": 10, "latest": date(2026, 3, 9), "oldest": date(2026, 1, 1), "total": 1000},
            {"n": 5, "latest": date(2026, 3, 9), "total": 500},
        ])

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        report = asyncio.run(run_health_check(mock_pool))

        assert report.daily_symbols == 10
        assert report.needs_backfill is True
        assert any("Only 10 symbols" in issue for issue in report.issues)

    def test_empty_db(self) -> None:
        """Empty database returns needs_backfill with no-data issue."""
        import asyncio
        from src.data.health_check import run_health_check

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(side_effect=[
            {"n": 0, "latest": None, "oldest": None, "total": 0},
            {"n": 0, "latest": None, "total": 0},
        ])

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        report = asyncio.run(run_health_check(mock_pool))

        assert report.daily_symbols == 0
        assert report.needs_backfill is True
        assert any("No daily OHLCV" in issue for issue in report.issues)

"""Tests for pre-market scanner Celery wrapper."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest


class TestPreMarketScanner:
    def test_scanner_task_returns_result_count(self):
        from src.tasks.scanner_tasks import run_premarket_scan

        with (
            patch("src.tasks.scanner_tasks._run_scan", new_callable=AsyncMock) as mock_scan,
            patch("src.tasks.scanner_tasks._cache_results", new_callable=AsyncMock),
        ):
            mock_scan.return_value = {"symbols": ["RELIANCE", "TCS", "INFY"], "scan_type": "momentum"}
            result = run_premarket_scan()
            assert result["symbol_count"] == 3
            assert result["scan_type"] == "momentum"

    def test_scanner_task_caches_to_redis(self):
        from src.tasks.scanner_tasks import run_premarket_scan

        with (
            patch("src.tasks.scanner_tasks._run_scan", new_callable=AsyncMock) as mock_scan,
            patch("src.tasks.scanner_tasks._cache_results", new_callable=AsyncMock) as mock_cache,
        ):
            mock_scan.return_value = {"symbols": ["RELIANCE"], "scan_type": "momentum"}
            run_premarket_scan()
            mock_cache.assert_called_once()

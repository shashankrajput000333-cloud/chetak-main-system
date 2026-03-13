"""Tests for factor attribution Celery task."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch


class TestAttributionTask:
    def test_attribution_task_returns_result(self):
        from src.tasks.attribution_tasks import compute_attribution

        with (
            patch("src.tasks.attribution_tasks._compute_attribution", new_callable=AsyncMock) as mock_compute,
            patch("src.tasks.attribution_tasks._cache_attribution", new_callable=AsyncMock),
        ):
            mock_compute.return_value = {"status": "computed", "period_days": 20, "trade_count": 5}
            result = compute_attribution()
            assert result["status"] == "computed"
            assert result["trade_count"] == 5

    def test_attribution_caches_to_redis(self):
        from src.tasks.attribution_tasks import compute_attribution

        with (
            patch("src.tasks.attribution_tasks._compute_attribution", new_callable=AsyncMock) as mock_compute,
            patch("src.tasks.attribution_tasks._cache_attribution", new_callable=AsyncMock) as mock_cache,
        ):
            mock_compute.return_value = {"status": "computed", "period_days": 20}
            compute_attribution()
            mock_cache.assert_called_once()

"""Tests for batch backtest API endpoints.

Tests verify:
1. POST /backtest/batch — submits task, returns task_id
2. GET /backtest/batch/{task_id} — polls results from Redis
3. Error handling (Celery unavailable, Redis unavailable)
4. Nifty 200 expansion message
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import orjson
import pytest


class TestBatchBacktestSubmit:
    """Tests for POST /api/v1/backtest/batch."""

    @pytest.mark.asyncio
    async def test_submit_returns_task_id(self, auth_client) -> None:
        """Successful submit should return task_id and PENDING status."""
        mock_result = MagicMock()
        mock_result.id = "celery-task-abc123"

        mock_celery = MagicMock()
        mock_celery.send_task = MagicMock(return_value=mock_result)

        with patch(
            "src.api.v1.endpoints.backtest._get_celery_app",
            return_value=mock_celery,
        ):
            resp = await auth_client.post(
                "/api/v1/backtest/batch",
                json={
                    "strategy_name": "ema_crossover",
                    "symbols": ["NSE:RELIANCE", "NSE:TCS"],
                    "timeframes": ["1m"],
                    "start_date": "2025-01-01",
                    "end_date": "2025-06-30",
                },
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["task_id"] == "celery-task-abc123"
        assert data["status"] == "PENDING"
        assert "2 symbols" in data["message"]
        assert "1 timeframes" in data["message"]

    @pytest.mark.asyncio
    async def test_submit_nifty_200_message(self, auth_client) -> None:
        """Submitting nifty_200 shows 202 symbols in message."""
        mock_result = MagicMock()
        mock_result.id = "celery-task-nifty200"

        mock_celery = MagicMock()
        mock_celery.send_task = MagicMock(return_value=mock_result)

        with patch(
            "src.api.v1.endpoints.backtest._get_celery_app",
            return_value=mock_celery,
        ):
            resp = await auth_client.post(
                "/api/v1/backtest/batch",
                json={
                    "strategy_name": "fibonacci_retracement",
                    "symbols": ["nifty_200"],
                    "timeframes": ["1m", "5m", "15m"],
                    "start_date": "2025-01-01",
                    "end_date": "2026-03-24",
                },
            )

        assert resp.status_code == 200
        data = resp.json()
        assert "202 symbols" in data["message"]
        assert "3 timeframes" in data["message"]
        assert "606 runs" in data["message"]

    @pytest.mark.asyncio
    async def test_submit_celery_unavailable(self, auth_client) -> None:
        """When Celery app is not available, return 503."""
        with patch(
            "src.api.v1.endpoints.backtest._get_celery_app",
            return_value=None,
        ):
            resp = await auth_client.post(
                "/api/v1/backtest/batch",
                json={
                    "strategy_name": "ema_crossover",
                    "symbols": ["NSE:RELIANCE"],
                    "timeframes": ["1m"],
                    "start_date": "2025-01-01",
                    "end_date": "2025-06-30",
                },
            )

        assert resp.status_code == 503

    @pytest.mark.asyncio
    async def test_submit_missing_strategy_name(self, auth_client) -> None:
        """Missing required field should return 422."""
        resp = await auth_client.post(
            "/api/v1/backtest/batch",
            json={
                "symbols": ["NSE:RELIANCE"],
                "timeframes": ["1m"],
                "start_date": "2025-01-01",
                "end_date": "2025-06-30",
            },
        )
        assert resp.status_code == 422


class TestBatchBacktestStatus:
    """Tests for GET /api/v1/backtest/batch/{task_id}."""

    @pytest.mark.asyncio
    async def test_get_completed_result(self, auth_client) -> None:
        """When Redis has completed result, return full response."""
        completed_data = orjson.dumps({
            "status": "COMPLETED",
            "task_id": "task-xyz",
            "strategy_name": "ema_crossover",
            "total_runs": 2,
            "completed": 2,
            "errors": 0,
            "results": {
                "NSE:RELIANCE": {
                    "1m": {
                        "symbol": "NSE:RELIANCE",
                        "timeframe": "1m",
                        "total_pnl": 5000.0,
                        "total_trades": 10,
                        "win_rate": 0.6,
                        "sharpe_ratio": 1.2,
                        "sortino_ratio": 1.5,
                        "max_drawdown": 5.0,
                        "profit_factor": 1.5,
                        "elapsed_ms": 100.0,
                    }
                },
            },
            "statistics": {
                "pbo": 0.35,
                "min_btl_years": 0.15,
                "best_trial": "NSE:RELIANCE:1m",
                "best_sharpe": 1.2,
                "deflated_sharpe_ratio": 0.88,
                "n_trials": 2,
            },
        }).decode()

        # Create a mock RedisReader that returns our data
        mock_reader = AsyncMock()
        mock_reader.get = AsyncMock(return_value=completed_data)

        from src.api.deps import get_redis_reader
        auth_client._transport.app.dependency_overrides[get_redis_reader] = lambda: mock_reader

        resp = await auth_client.get("/api/v1/backtest/batch/task-xyz")

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "COMPLETED"
        assert data["completed"] == 2
        assert data["statistics"]["pbo"] == 0.35
        assert data["statistics"]["min_btl_years"] == 0.15
        assert "NSE:RELIANCE" in data["results"]

        # Cleanup
        auth_client._transport.app.dependency_overrides.pop(get_redis_reader, None)

    @pytest.mark.asyncio
    async def test_get_running_result(self, auth_client) -> None:
        """When task is still running, return progress."""
        running_data = orjson.dumps({
            "status": "RUNNING",
            "total_runs": 10,
            "completed": 3,
            "errors": 0,
            "strategy_name": "ema_crossover",
        }).decode()

        mock_reader = AsyncMock()
        mock_reader.get = AsyncMock(return_value=running_data)

        from src.api.deps import get_redis_reader
        auth_client._transport.app.dependency_overrides[get_redis_reader] = lambda: mock_reader

        resp = await auth_client.get("/api/v1/backtest/batch/task-running")

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "RUNNING"
        assert data["completed"] == 3
        assert data["total_runs"] == 10

        auth_client._transport.app.dependency_overrides.pop(get_redis_reader, None)

    @pytest.mark.asyncio
    async def test_get_not_found_without_celery(self, auth_client) -> None:
        """When not in Redis and no Celery, return 404."""
        mock_reader = AsyncMock()
        mock_reader.get = AsyncMock(return_value=None)

        from src.api.deps import get_redis_reader
        auth_client._transport.app.dependency_overrides[get_redis_reader] = lambda: mock_reader

        with patch(
            "src.api.v1.endpoints.backtest._get_celery_app",
            return_value=None,
        ):
            resp = await auth_client.get("/api/v1/backtest/batch/nonexistent")

        assert resp.status_code == 404

        auth_client._transport.app.dependency_overrides.pop(get_redis_reader, None)

    @pytest.mark.asyncio
    async def test_redis_unavailable(self, auth_client) -> None:
        """When Redis reader is None, return 503."""
        from src.api.deps import get_redis_reader
        auth_client._transport.app.dependency_overrides[get_redis_reader] = lambda: None

        resp = await auth_client.get("/api/v1/backtest/batch/task-x")

        assert resp.status_code == 503

        auth_client._transport.app.dependency_overrides.pop(get_redis_reader, None)

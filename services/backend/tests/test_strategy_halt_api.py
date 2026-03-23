"""Tests for per-strategy halt/resume API endpoints."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from src.api.deps import get_redis_writer


class TestStrategyHaltEndpoint:
    @pytest.mark.asyncio
    async def test_halt_strategy(self, auth_client) -> None:
        """POST /risk/strategies/{id}/halt publishes halt message."""
        mock_writer = AsyncMock()
        mock_writer.publish = AsyncMock(return_value=None)

        # Override the DI provider for redis_writer
        auth_client._transport.app.dependency_overrides[get_redis_writer] = lambda: mock_writer

        resp = await auth_client.post(
            "/api/v1/risk/strategies/momentum_1/halt",
            json={"reason": "testing"},
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "halt_requested"
        assert data["strategy_id"] == "momentum_1"

        mock_writer.publish.assert_awaited_once()
        call_args = mock_writer.publish.call_args
        # RedisWriterAdapter.publish(db, channel, message)
        assert call_args[0][0] == 2  # Redis DB 2
        assert call_args[0][1] == "killswitch:strategy"

    @pytest.mark.asyncio
    async def test_resume_strategy(self, auth_client) -> None:
        """POST /risk/strategies/{id}/resume publishes resume message."""
        mock_writer = AsyncMock()
        mock_writer.publish = AsyncMock(return_value=None)

        auth_client._transport.app.dependency_overrides[get_redis_writer] = lambda: mock_writer

        resp = await auth_client.post(
            "/api/v1/risk/strategies/momentum_1/resume",
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "resume_requested"
        assert data["strategy_id"] == "momentum_1"

        mock_writer.publish.assert_awaited_once()
        call_args = mock_writer.publish.call_args
        assert call_args[0][0] == 2  # Redis DB 2
        assert call_args[0][1] == "killswitch:strategy"

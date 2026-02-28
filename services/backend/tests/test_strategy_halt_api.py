"""Tests for per-strategy halt/resume API endpoints."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest


class TestStrategyHaltEndpoint:
    @pytest.mark.asyncio
    async def test_halt_strategy(self, auth_client) -> None:
        """POST /risk/strategies/{id}/halt publishes halt message."""
        mock_redis = AsyncMock()
        mock_redis.publish = AsyncMock(return_value=1)
        mock_redis_mgr = AsyncMock()
        mock_redis_mgr.get = AsyncMock(return_value=mock_redis)

        # Set redis_manager on app state
        auth_client._transport.app.state.redis_manager = mock_redis_mgr

        resp = await auth_client.post(
            "/api/v1/risk/strategies/momentum_1/halt",
            json={"reason": "testing"},
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "halt_requested"
        assert data["strategy_id"] == "momentum_1"

        mock_redis.publish.assert_awaited_once()
        call_args = mock_redis.publish.call_args
        assert call_args[0][0] == "killswitch:strategy"

    @pytest.mark.asyncio
    async def test_resume_strategy(self, auth_client) -> None:
        """POST /risk/strategies/{id}/resume publishes resume message."""
        mock_redis = AsyncMock()
        mock_redis.publish = AsyncMock(return_value=1)
        mock_redis_mgr = AsyncMock()
        mock_redis_mgr.get = AsyncMock(return_value=mock_redis)

        auth_client._transport.app.state.redis_manager = mock_redis_mgr

        resp = await auth_client.post(
            "/api/v1/risk/strategies/momentum_1/resume",
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "resume_requested"
        assert data["strategy_id"] == "momentum_1"

        mock_redis.publish.assert_awaited_once()

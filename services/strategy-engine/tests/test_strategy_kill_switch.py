"""Tests for per-strategy kill switch listener (killswitch:strategy channel)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import orjson
import pytest

from src.communication.kill_switch_sync import KillSwitchSync


def _make_kill_switch():
    ks = MagicMock()
    ks.halt_strategy = MagicMock()
    ks.resume_strategy = MagicMock()
    return ks


def _make_pubsub_message(action: str, strategy_id: str, **extra) -> dict:
    """Build a Redis pub/sub message dict."""
    payload = {"action": action, "strategy_id": strategy_id, **extra}
    return {"type": "message", "data": orjson.dumps(payload)}


class TestStrategyKillSwitchListener:
    """Tests for _listen_strategy_channel()."""

    @pytest.mark.asyncio
    async def test_halt_message_calls_halt_strategy(self) -> None:
        """Halt action calls kill_switch.halt_strategy(sid, reason)."""
        ks = _make_kill_switch()
        mock_redis = AsyncMock()
        mock_pubsub = AsyncMock()

        messages = [
            {"type": "subscribe", "data": None},
            _make_pubsub_message("halt", "momentum_1", reason="testing", triggered_by="api:admin"),
        ]

        async def _listen_gen():
            for m in messages:
                yield m

        mock_pubsub.subscribe = AsyncMock()
        mock_pubsub.listen = _listen_gen
        mock_redis.pubsub = MagicMock(return_value=mock_pubsub)

        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(return_value=mock_redis)

        sync = KillSwitchSync(kill_switch=ks, redis_manager=mock_mgr, redis_db=5, session_redis_db=2)

        await sync._listen_strategy_channel()

        ks.halt_strategy.assert_called_once_with("momentum_1", "testing")

    @pytest.mark.asyncio
    async def test_resume_message_calls_resume_strategy(self) -> None:
        """Resume action calls kill_switch.resume_strategy(sid)."""
        ks = _make_kill_switch()
        mock_redis = AsyncMock()
        mock_pubsub = AsyncMock()

        messages = [
            {"type": "subscribe", "data": None},
            _make_pubsub_message("resume", "momentum_1", triggered_by="api:admin"),
        ]

        async def _listen_gen():
            for m in messages:
                yield m

        mock_pubsub.subscribe = AsyncMock()
        mock_pubsub.listen = _listen_gen
        mock_redis.pubsub = MagicMock(return_value=mock_pubsub)

        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(return_value=mock_redis)

        sync = KillSwitchSync(kill_switch=ks, redis_manager=mock_mgr, redis_db=5, session_redis_db=2)

        await sync._listen_strategy_channel()

        ks.resume_strategy.assert_called_once_with("momentum_1")

    @pytest.mark.asyncio
    async def test_unknown_action_ignored(self) -> None:
        """Unknown action does not call halt or resume."""
        ks = _make_kill_switch()
        mock_redis = AsyncMock()
        mock_pubsub = AsyncMock()

        messages = [
            {"type": "subscribe", "data": None},
            _make_pubsub_message("restart", "momentum_1"),
        ]

        async def _listen_gen():
            for m in messages:
                yield m

        mock_pubsub.subscribe = AsyncMock()
        mock_pubsub.listen = _listen_gen
        mock_redis.pubsub = MagicMock(return_value=mock_pubsub)

        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(return_value=mock_redis)

        sync = KillSwitchSync(kill_switch=ks, redis_manager=mock_mgr, redis_db=5, session_redis_db=2)

        await sync._listen_strategy_channel()

        ks.halt_strategy.assert_not_called()
        ks.resume_strategy.assert_not_called()

    @pytest.mark.asyncio
    async def test_redis_error_swallowed(self) -> None:
        """Redis connection error does not crash -- logged and exits."""
        ks = _make_kill_switch()
        mock_mgr = AsyncMock()
        mock_mgr.get = AsyncMock(side_effect=ConnectionError("Redis down"))

        sync = KillSwitchSync(kill_switch=ks, redis_manager=mock_mgr, redis_db=5, session_redis_db=2)

        # Should not raise
        await sync._listen_strategy_channel()

        ks.halt_strategy.assert_not_called()

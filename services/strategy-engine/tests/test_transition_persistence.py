"""Tests for TransitionPersistPublisher — brain → Redis Stream bridge."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.communication.transition_persistence import (
    TransitionPersistPublisher,
    _extract_entity_id,
)


def _make_redis_manager() -> tuple[MagicMock, AsyncMock]:
    """Create mock RedisManager + Redis connection."""
    redis = AsyncMock()
    manager = MagicMock()
    manager.get = AsyncMock(return_value=redis)
    return manager, redis


def _sample_record_dict() -> dict:
    return {
        "from_state": "normal",
        "to_state": "cautious",
        "trigger": "vol_spike",
        "timestamp_ms": 1711200000000,
        "reason": "annualized vol > 25%",
        "actor": "autonomous:adaptive_risk",
        "guards_evaluated": ["vol_threshold"],
        "guards_passed": ["vol_threshold"],
        "metrics_snapshot": {"annualized_vol": 0.28},
        "manager": "adaptive_risk",
    }


class TestTransitionPersistPublisher:
    @pytest.mark.asyncio
    async def test_async_publish_xadds_to_stream(self) -> None:
        """_async_publish should XADD to correct stream with correct fields."""
        rm, redis = _make_redis_manager()
        pub = TransitionPersistPublisher(rm, db=3)
        record = _sample_record_dict()

        await pub._async_publish(record)

        redis.xadd.assert_called_once()
        call_args = redis.xadd.call_args
        assert call_args.args[0] == "autonomous:transitions:persist"
        fields = call_args.args[1]
        assert fields["manager"] == "adaptive_risk"
        assert fields["from_state"] == "normal"
        assert fields["to_state"] == "cautious"
        assert fields["trigger"] == "vol_spike"

    @pytest.mark.asyncio
    async def test_async_publish_serializes_json_fields(self) -> None:
        """metrics_snapshot and guards should be JSON-encoded strings."""
        rm, redis = _make_redis_manager()
        pub = TransitionPersistPublisher(rm, db=3)
        record = _sample_record_dict()

        await pub._async_publish(record)

        fields = redis.xadd.call_args.args[1]
        # These should be JSON strings (Redis Streams store only text)
        assert '"annualized_vol"' in fields["metrics_snapshot"]
        assert '"vol_threshold"' in fields["guards_evaluated"]

    @pytest.mark.asyncio
    async def test_async_publish_uses_correct_db(self) -> None:
        """Should connect to Redis DB 3."""
        rm, redis = _make_redis_manager()
        pub = TransitionPersistPublisher(rm, db=3)

        await pub._async_publish(_sample_record_dict())
        rm.get.assert_called_with(3)

    @pytest.mark.asyncio
    async def test_async_publish_maxlen(self) -> None:
        """Stream should have approximate maxlen 100_000."""
        rm, redis = _make_redis_manager()
        pub = TransitionPersistPublisher(rm, db=3)

        await pub._async_publish(_sample_record_dict())
        call_kwargs = redis.xadd.call_args.kwargs
        assert call_kwargs.get("maxlen") == 100_000
        assert call_kwargs.get("approximate") is True

    @pytest.mark.asyncio
    async def test_async_publish_swallows_errors(self) -> None:
        """Redis failure must not propagate."""
        rm, redis = _make_redis_manager()
        redis.xadd = AsyncMock(side_effect=ConnectionError("Redis down"))
        pub = TransitionPersistPublisher(rm, db=3)

        # Should NOT raise
        await pub._async_publish(_sample_record_dict())

    def test_sync_publish_schedules_task(self) -> None:
        """publish() should schedule _async_publish via create_task."""
        rm, redis = _make_redis_manager()
        pub = TransitionPersistPublisher(rm, db=3)

        loop = MagicMock()
        loop.is_closed.return_value = False
        pub.set_loop(loop)

        pub.publish(_sample_record_dict())
        loop.create_task.assert_called_once()

    def test_sync_publish_no_loop_is_noop(self) -> None:
        """publish() without loop set should silently do nothing."""
        rm, _ = _make_redis_manager()
        pub = TransitionPersistPublisher(rm, db=3)

        # Should NOT raise
        pub.publish(_sample_record_dict())


class TestExtractEntityId:
    def test_with_colon(self) -> None:
        assert _extract_entity_id("strategy_health:ema_1") == "ema_1"

    def test_without_colon(self) -> None:
        assert _extract_entity_id("adaptive_risk") == "global"

    def test_multiple_colons(self) -> None:
        assert _extract_entity_id("paper_to_live:strat:v2") == "strat:v2"

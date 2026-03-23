"""Tests for RiskMultiplierPublisher — engine → Redis DB 5 bridge."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import orjson
import pytest

from src.communication.risk_multiplier_publisher import RiskMultiplierPublisher


def _make_manager_mock(regime: str = "normal") -> MagicMock:
    """Create mock AdaptiveRiskManager with get_multipliers_dict."""
    mgr = MagicMock()
    mgr.get_multipliers_dict.return_value = {
        "regime": regime,
        "position_size": 0.6 if regime == "cautious" else 1.0,
        "daily_loss_limit": 0.7 if regime == "cautious" else 1.0,
        "sector_cap": 0.20 if regime == "cautious" else 0.30,
        "kelly_fraction": 0.5 if regime == "cautious" else 1.0,
        "annualized_vol": 0.25,
        "updated_ms": 1000,
    }
    return mgr


def _make_redis_manager() -> tuple[MagicMock, AsyncMock]:
    """Create mock RedisManager + Redis connection."""
    redis = AsyncMock()
    manager = MagicMock()
    manager.get = AsyncMock(return_value=redis)
    return manager, redis


class TestRiskMultiplierPublish:
    @pytest.mark.asyncio
    async def test_publishes_correct_json_to_redis(self) -> None:
        """Multipliers dict serialized and written to correct key."""
        rm, redis = _make_redis_manager()
        pub = RiskMultiplierPublisher(rm, oms_db=5)
        mgr = _make_manager_mock("cautious")

        result = await pub.publish(mgr, force=True)

        assert result is True
        redis.set.assert_called_once()
        call_args = redis.set.call_args
        assert call_args.args[0] == "autonomous:risk:multipliers"
        data = orjson.loads(call_args.args[1])
        assert data["regime"] == "cautious"
        assert data["position_size"] == 0.6

    @pytest.mark.asyncio
    async def test_ttl_is_120_seconds(self) -> None:
        """Key must have 120s TTL."""
        rm, redis = _make_redis_manager()
        pub = RiskMultiplierPublisher(rm)
        mgr = _make_manager_mock()

        await pub.publish(mgr, force=True)

        call_kwargs = redis.set.call_args.kwargs
        assert call_kwargs.get("ex") == 120

    @pytest.mark.asyncio
    async def test_throttling_prevents_rapid_publish(self) -> None:
        """Second publish within 30s should be throttled."""
        rm, redis = _make_redis_manager()
        pub = RiskMultiplierPublisher(rm)
        mgr = _make_manager_mock()

        # First publish succeeds
        result1 = await pub.publish(mgr, force=True)
        assert result1 is True

        # Second publish within 30s should be throttled
        result2 = await pub.publish(mgr)
        assert result2 is False
        # Only one set call
        assert redis.set.call_count == 1

    @pytest.mark.asyncio
    async def test_force_bypasses_throttle(self) -> None:
        """force=True should bypass throttle."""
        rm, redis = _make_redis_manager()
        pub = RiskMultiplierPublisher(rm)
        mgr = _make_manager_mock()

        await pub.publish(mgr, force=True)
        result = await pub.publish(mgr, force=True)
        assert result is True
        assert redis.set.call_count == 2

    @pytest.mark.asyncio
    async def test_redis_error_returns_false(self) -> None:
        """Redis unavailable should return False, not raise."""
        rm, redis = _make_redis_manager()
        redis.set = AsyncMock(side_effect=ConnectionError("Redis down"))
        pub = RiskMultiplierPublisher(rm)
        mgr = _make_manager_mock()

        result = await pub.publish(mgr, force=True)
        assert result is False

    @pytest.mark.asyncio
    async def test_uses_oms_db(self) -> None:
        """Should call redis_manager.get(oms_db)."""
        rm, redis = _make_redis_manager()
        pub = RiskMultiplierPublisher(rm, oms_db=5)
        mgr = _make_manager_mock()

        await pub.publish(mgr, force=True)
        rm.get.assert_called_with(5)

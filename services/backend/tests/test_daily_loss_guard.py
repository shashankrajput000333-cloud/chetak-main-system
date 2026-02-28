"""Tests for OMS daily loss guard (defense-in-depth)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.oms.guards.daily_loss_guard import DailyLossGuard


def _make_request():
    """Minimal OrderRequest for guard testing."""
    req = MagicMock()
    req.strategy_id = "test_strat"
    req.symbol = "NSE:RELIANCE"
    req.idempotency_key = ""
    return req


def _make_redis_manager(pnl_value=None, error=False):
    """Build mock RedisManager returning given P&L from engine:daily_pnl."""
    mock_redis = AsyncMock()
    if error:
        mock_redis.get = AsyncMock(side_effect=ConnectionError("Redis down"))
    elif pnl_value is None:
        mock_redis.get = AsyncMock(return_value=None)
    else:
        mock_redis.get = AsyncMock(return_value=str(pnl_value))

    mock_mgr = AsyncMock()
    mock_mgr.get = AsyncMock(return_value=mock_redis)
    return mock_mgr


class TestDailyLossGuard:
    def setup_method(self):
        self.guard = DailyLossGuard(daily_loss_limit=50_000.0)
        self.request = _make_request()

    @pytest.mark.asyncio
    async def test_loss_exceeds_limit_rejects(self) -> None:
        """Daily loss beyond -50K rejects the order."""
        mgr = _make_redis_manager(pnl_value=-60_000.0)
        ack = await self.guard.check(self.request, mgr)
        assert ack is not None
        assert ack.status == "rejected"
        assert "Daily loss" in ack.reason

    @pytest.mark.asyncio
    async def test_profit_allows(self) -> None:
        """Positive P&L allows the order."""
        mgr = _make_redis_manager(pnl_value=5_000.0)
        ack = await self.guard.check(self.request, mgr)
        assert ack is None

    @pytest.mark.asyncio
    async def test_loss_within_limit_allows(self) -> None:
        """Loss within limit allows the order."""
        mgr = _make_redis_manager(pnl_value=-30_000.0)
        ack = await self.guard.check(self.request, mgr)
        assert ack is None

    @pytest.mark.asyncio
    async def test_missing_key_allows_failopen(self) -> None:
        """Missing Redis key (engine not started) -> fail-open."""
        mgr = _make_redis_manager(pnl_value=None)
        ack = await self.guard.check(self.request, mgr)
        assert ack is None

    @pytest.mark.asyncio
    async def test_redis_error_allows_failopen(self) -> None:
        """Redis connection error -> fail-open."""
        mgr = _make_redis_manager(error=True)
        ack = await self.guard.check(self.request, mgr)
        assert ack is None

    @pytest.mark.asyncio
    async def test_exact_boundary_allows(self) -> None:
        """Loss exactly at limit (not beyond) -> allows."""
        mgr = _make_redis_manager(pnl_value=-50_000.0)
        ack = await self.guard.check(self.request, mgr)
        assert ack is None  # < -limit, not <= -limit

"""Tests for active DailyLossGuard with breach callback."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.oms.guards.daily_loss_guard import DailyLossGuard


def _make_request():
    req = MagicMock()
    req.strategy_id = "test_strat"
    req.symbol = "NSE:RELIANCE"
    req.idempotency_key = ""
    return req


def _make_redis_manager(pnl_value):
    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=str(pnl_value))
    mock_mgr = AsyncMock()
    mock_mgr.get = AsyncMock(return_value=mock_redis)
    return mock_mgr


class TestDailyLossGuardActive:
    @pytest.mark.asyncio
    async def test_breach_fires_callback(self) -> None:
        """On breach, on_breach callback is invoked with pnl and limit."""
        callback = AsyncMock()
        guard = DailyLossGuard(daily_loss_limit=50_000.0, on_breach=callback)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        await guard.check(request, mgr)

        callback.assert_awaited_once_with(-60_000.0, 50_000.0)

    @pytest.mark.asyncio
    async def test_breach_fires_only_once(self) -> None:
        """Callback fires once per breach, not on every rejected order."""
        callback = AsyncMock()
        guard = DailyLossGuard(daily_loss_limit=50_000.0, on_breach=callback)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        await guard.check(request, mgr)
        await guard.check(request, mgr)
        await guard.check(request, mgr)

        assert callback.await_count == 1

    @pytest.mark.asyncio
    async def test_no_callback_still_rejects(self) -> None:
        """Without callback, guard still rejects orders (backward compat)."""
        guard = DailyLossGuard(daily_loss_limit=50_000.0)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        ack = await guard.check(request, mgr)
        assert ack is not None

    @pytest.mark.asyncio
    async def test_breach_callback_error_still_rejects(self) -> None:
        """If callback throws, order is still rejected."""
        callback = AsyncMock(side_effect=RuntimeError("kill switch broken"))
        guard = DailyLossGuard(daily_loss_limit=50_000.0, on_breach=callback)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        ack = await guard.check(request, mgr)
        assert ack is not None  # still rejected

    @pytest.mark.asyncio
    async def test_reset_daily_clears_breach(self) -> None:
        """reset_daily() clears breach flag so callback can fire again next day."""
        callback = AsyncMock()
        guard = DailyLossGuard(daily_loss_limit=50_000.0, on_breach=callback)
        request = _make_request()
        mgr = _make_redis_manager(-60_000.0)

        await guard.check(request, mgr)
        assert callback.await_count == 1

        guard.reset_daily()

        await guard.check(request, mgr)
        assert callback.await_count == 2

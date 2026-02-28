"""Tests for periodic broker funds fetching."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.asyncio
async def test_funds_fetch_updates_cache() -> None:
    """Fetching funds from broker updates FundsCache with real values."""
    from src.oms.funds_cache import FundsCache

    cache = FundsCache(default_capital=2_000_000.0)
    assert cache.available_capital == 2_000_000.0  # default

    # Simulate broker response
    mock_funds = MagicMock()
    mock_funds.available_cash = 150_000.0
    mock_funds.used_margin = 30_000.0
    mock_funds.total_balance = 180_000.0

    mock_adapter = AsyncMock()
    mock_adapter.get_funds = AsyncMock(return_value=mock_funds)

    mock_router = MagicMock()
    mock_router._adapters = {"fyers": mock_adapter}

    from src.main import _periodic_funds_fetch

    # Run one iteration with interval=0 so it fetches once then we cancel
    task = asyncio.create_task(_periodic_funds_fetch(cache, mock_router, interval=0))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert cache.available_capital == 150_000.0
    assert cache.is_stale is False


@pytest.mark.asyncio
async def test_funds_fetch_skips_failing_brokers() -> None:
    """If first broker fails, falls through to second."""
    from src.oms.funds_cache import FundsCache

    cache = FundsCache()

    mock_funds = MagicMock()
    mock_funds.available_cash = 99_000.0
    mock_funds.used_margin = 1_000.0
    mock_funds.total_balance = 100_000.0

    failing_adapter = AsyncMock()
    failing_adapter.get_funds = AsyncMock(side_effect=RuntimeError("timeout"))

    working_adapter = AsyncMock()
    working_adapter.get_funds = AsyncMock(return_value=mock_funds)

    mock_router = MagicMock()
    mock_router._adapters = {"zerodha": failing_adapter, "fyers": working_adapter}

    from src.main import _periodic_funds_fetch

    task = asyncio.create_task(_periodic_funds_fetch(cache, mock_router, interval=0))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert cache.available_capital == 99_000.0


@pytest.mark.asyncio
async def test_funds_fetch_no_adapters_keeps_default() -> None:
    """Empty router keeps default capital."""
    from src.oms.funds_cache import FundsCache

    cache = FundsCache(default_capital=500_000.0)
    mock_router = MagicMock()
    mock_router._adapters = {}

    from src.main import _periodic_funds_fetch

    task = asyncio.create_task(_periodic_funds_fetch(cache, mock_router, interval=0))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert cache.available_capital == 500_000.0

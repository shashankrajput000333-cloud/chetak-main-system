"""Tests for OrderRouter public API methods."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.oms.lifecycle.order_router import OrderRouter


@pytest.fixture()
def router():
    r = OrderRouter()
    mock_adapter = AsyncMock()
    mock_adapter.get_positions = AsyncMock(return_value=[])
    mock_adapter.get_order_status = AsyncMock(return_value="filled")
    r._adapters["test_broker"] = mock_adapter
    r._health["test_broker"] = MagicMock(is_connected=True)
    return r


class TestOrderRouterPublicAPI:
    async def test_get_broker_positions_known(self, router):
        result = await router.get_broker_positions("test_broker")
        assert result == []
        router._adapters["test_broker"].get_positions.assert_awaited_once()

    async def test_get_broker_positions_unknown(self, router):
        result = await router.get_broker_positions("unknown")
        assert result == []

    async def test_get_broker_order_status_known(self, router):
        result = await router.get_broker_order_status("test_broker", "BO-123")
        assert result == "filled"
        router._adapters["test_broker"].get_order_status.assert_awaited_once_with("BO-123")

    async def test_get_broker_order_status_unknown(self, router):
        result = await router.get_broker_order_status("unknown", "BO-123")
        assert result is None

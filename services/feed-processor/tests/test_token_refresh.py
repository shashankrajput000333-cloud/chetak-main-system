"""Tests for proactive token refresh wiring."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_identity_service_started_in_processor() -> None:
    """IdentityService.start() is called during processor startup."""
    from src.config import FeedConfig
    from src.processing.processor import OptimizedFeedProcessor

    config = FeedConfig()
    processor = OptimizedFeedProcessor(config)

    # Replace the identity service with a mock after it's set in start()
    mock_identity = AsyncMock()
    mock_identity.start = AsyncMock()

    # Mock all heavy startup deps
    processor._redis_manager = AsyncMock()
    processor._redis = AsyncMock()

    mock_broker_mgr = AsyncMock()
    mock_broker_mgr.set_identity_service = MagicMock()
    mock_broker_mgr.start = AsyncMock()
    mock_broker_mgr.inject_redis = MagicMock()

    mock_dispatcher = AsyncMock()
    mock_dispatcher.start = AsyncMock()

    with patch("src.processing.processor.BrokerConnectionManager", return_value=mock_broker_mgr), \
         patch("src.processing.processor.TieredDispatcher", return_value=mock_dispatcher), \
         patch("src.processing.processor.IdentityService", return_value=mock_identity), \
         patch("src.processing.processor.start_grpc_server", AsyncMock(return_value=AsyncMock())):
        await processor.start()

    mock_identity.start.assert_awaited_once()
    assert processor._identity_service is mock_identity


@pytest.mark.asyncio
async def test_refresher_registered_for_broker() -> None:
    """register_refresher() is called for each broker after connect."""
    from src.broker_adapters.connection_manager import BrokerConnectionManager

    mock_identity = MagicMock()
    mock_identity.register_refresher = MagicMock()

    mock_loop = asyncio.get_running_loop()

    mgr = BrokerConnectionManager.__new__(BrokerConnectionManager)
    mgr._identity = mock_identity
    mgr._adapters = {}
    mgr._tick_queue = AsyncMock()
    mgr._loop = mock_loop
    mgr._config = MagicMock()
    mgr._config.brokers = ["fyers"]

    mock_adapter = MagicMock()
    mock_adapter.set_tick_queue = MagicMock()
    mock_adapter.store_credentials = MagicMock()
    mock_adapter.set_credential_refresher = MagicMock()
    mock_adapter.connect = MagicMock()

    with patch.object(mgr, "_create_adapter", return_value=mock_adapter), \
         patch.object(mgr, "_load_credentials", return_value={"access_token": "tok123"}), \
         patch.object(mgr, "_store_broker_session", AsyncMock()), \
         patch.object(mgr, "_build_broker_metadata", return_value={}):
        await mgr._start_broker("fyers")

    mock_identity.register_refresher.assert_called_once()
    call_args = mock_identity.register_refresher.call_args
    assert call_args[0][0] == "fyers"  # broker name
    assert callable(call_args[0][1])   # async callback

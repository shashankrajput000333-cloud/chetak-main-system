"""Tests for scout's /api/v1/historical REST endpoint."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from src.health import app, configure


class TestHistoricalEndpoint:
    @pytest.mark.asyncio
    async def test_returns_candles(self):
        """Calls broker get_historical and returns candles."""
        mock_processor = MagicMock()
        mock_adapter = MagicMock()
        mock_adapter.is_connected.return_value = True
        mock_adapter.get_historical.return_value = [
            {"date": 1741490100, "open": 100, "high": 101, "low": 99, "close": 100.5, "volume": 1000},
        ]
        mock_broker_mgr = MagicMock()
        mock_broker_mgr.connected_brokers = ["fyers"]
        mock_broker_mgr.get_primary_adapter.return_value = mock_adapter
        mock_processor._broker_mgr = mock_broker_mgr
        mock_processor._dispatcher = MagicMock()
        mock_processor._grpc_servicer = MagicMock()
        mock_processor._grpc_servicer.subscriber_count = 0

        configure(mock_processor)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                "/api/v1/historical",
                params={"symbol": "NSE:RELIANCE", "interval": "1m", "from": "1741490100", "to": "1741492800"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1
        assert len(data["candles"]) == 1
        assert data["broker"] == "fyers"

    @pytest.mark.asyncio
    async def test_no_broker_connected(self):
        """No connected brokers → empty candles with error."""
        mock_processor = MagicMock()
        mock_broker_mgr = MagicMock()
        mock_broker_mgr.connected_brokers = []
        mock_processor._broker_mgr = mock_broker_mgr
        mock_processor._dispatcher = MagicMock()

        configure(mock_processor)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                "/api/v1/historical",
                params={"symbol": "NSE:RELIANCE", "interval": "1m", "from": "1741490100", "to": "1741492800"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["candles"] == []
        assert "error" in data

    @pytest.mark.asyncio
    async def test_processor_not_ready(self):
        """Processor not configured → empty candles."""
        configure(None)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                "/api/v1/historical",
                params={"symbol": "NSE:RELIANCE", "interval": "1m", "from": "1741490100", "to": "1741492800"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["candles"] == []

    @pytest.mark.asyncio
    async def test_broker_error_returns_empty(self):
        """Broker adapter throws → returns empty candles with error."""
        mock_processor = MagicMock()
        mock_adapter = MagicMock()
        mock_adapter.is_connected.return_value = True
        mock_adapter.get_historical.side_effect = RuntimeError("Broker timeout")
        mock_broker_mgr = MagicMock()
        mock_broker_mgr.connected_brokers = ["fyers"]
        mock_broker_mgr.get_primary_adapter.return_value = mock_adapter
        mock_processor._broker_mgr = mock_broker_mgr
        mock_processor._dispatcher = MagicMock()
        mock_processor._grpc_servicer = MagicMock()
        mock_processor._grpc_servicer.subscriber_count = 0

        configure(mock_processor)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                "/api/v1/historical",
                params={"symbol": "NSE:RELIANCE", "interval": "1m", "from": "1741490100", "to": "1741492800"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["candles"] == []
        assert "error" in data

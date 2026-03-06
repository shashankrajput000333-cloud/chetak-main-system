"""Tests for GET /api/v1/market-data/fundamentals/{symbol} endpoint."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest


def _make_async_cm(return_value):
    """Create an async context manager mock for pool.acquire()."""
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=return_value)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def _make_record(data: dict):
    """Create a mock that behaves like an asyncpg Record."""
    record = MagicMock()
    record.__getitem__ = lambda self_, key: data[key]
    record.get = lambda key, default=None: data.get(key, default)
    record.__bool__ = lambda self_: True
    return record


class TestGetFundamentals:
    """GET /api/v1/market-data/fundamentals/{symbol}."""

    @pytest.fixture(autouse=True)
    def _setup_pool(self, client):
        """Patch the db object on src.main so _get_pool resolves a mock pool."""
        self.mock_conn = AsyncMock()
        self.mock_pool = MagicMock()
        self.mock_pool.acquire.return_value = _make_async_cm(self.mock_conn)

        mock_db = MagicMock()
        mock_db._pool = self.mock_pool
        mock_db.pool = self.mock_pool

        import src.main as main_module

        self._original_db = getattr(main_module, "db", None)
        main_module.db = mock_db
        yield
        # Restore
        if self._original_db is None:
            if hasattr(main_module, "db"):
                delattr(main_module, "db")
        else:
            main_module.db = self._original_db

    @pytest.mark.asyncio
    async def test_returns_404_when_no_data(self, auth_client):
        """Endpoint returns 404 when symbol has no fundamental data."""
        self.mock_conn.fetchrow = AsyncMock(return_value=None)

        resp = await auth_client.get(
            "/api/v1/market-data/fundamentals/NSE:UNKNOWN-EQ"
        )
        assert resp.status_code == 404
        assert "No fundamental data" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_returns_data_when_present(self, auth_client):
        """Endpoint returns fundamental data for a known symbol."""
        fake_row = {
            "symbol": "NSE:RELIANCE-EQ",
            "pe_ratio": 28.5,
            "pb_ratio": 2.1,
            "market_cap": 1_700_000_000_000.0,
            "sector": "Energy",
            "industry": "Oil & Gas Refining",
            "earnings_date": "2026-04-15",
            "dividend_yield": 0.45,
            "eps": 95.3,
            "book_value": 1050.0,
            "face_value": 10.0,
            "high_52w": 3200.0,
            "low_52w": 2100.0,
            "updated_at": "2026-03-01 10:00:00+05:30",
        }
        self.mock_conn.fetchrow = AsyncMock(return_value=_make_record(fake_row))

        resp = await auth_client.get(
            "/api/v1/market-data/fundamentals/NSE:RELIANCE-EQ"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "NSE:RELIANCE-EQ"
        assert data["pe_ratio"] == 28.5
        assert data["pb_ratio"] == 2.1
        assert data["market_cap"] == 1_700_000_000_000.0
        assert data["sector"] == "Energy"
        assert data["industry"] == "Oil & Gas Refining"
        assert data["dividend_yield"] == 0.45
        assert data["eps"] == 95.3
        assert data["book_value"] == 1050.0
        assert data["face_value"] == 10.0
        assert data["high_52w"] == 3200.0
        assert data["low_52w"] == 2100.0

    @pytest.mark.asyncio
    async def test_returns_partial_data_with_nulls(self, auth_client):
        """Endpoint returns partial data when some fields are NULL."""
        fake_row = {
            "symbol": "NSE:TCS-EQ",
            "pe_ratio": 32.0,
            "pb_ratio": None,
            "market_cap": None,
            "sector": "Technology",
            "industry": "",
            "earnings_date": None,
            "dividend_yield": None,
            "eps": None,
            "book_value": None,
            "face_value": None,
            "high_52w": None,
            "low_52w": None,
            "updated_at": "",
        }
        self.mock_conn.fetchrow = AsyncMock(return_value=_make_record(fake_row))

        resp = await auth_client.get(
            "/api/v1/market-data/fundamentals/NSE:TCS-EQ"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "NSE:TCS-EQ"
        assert data["pe_ratio"] == 32.0
        assert data["pb_ratio"] is None
        assert data["market_cap"] is None
        assert data["sector"] == "Technology"

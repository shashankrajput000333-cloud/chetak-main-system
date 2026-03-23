"""Tests for GET /api/v1/instruments/{symbol}/metadata endpoint.

Verifies:
  - Returns metadata for an existing symbol
  - Returns 404 for a missing symbol
  - Response includes all expected fields
  - Service layer correctly maps DB row to response
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.deps import get_instrument_service
from src.core.auth import get_current_user
from src.core.rate_limit import set_bypass as _set_rate_limit_bypass
from src.main import app
from src.services.impl.instrument_service import InstrumentServiceImpl


class TestInstrumentMetadataEndpoint:
    """HTTP-level tests for the metadata endpoint."""

    @pytest.fixture(autouse=True)
    def _setup(self):
        """Override DI dependencies for test isolation."""
        # Bypass auth
        app.dependency_overrides[get_current_user] = lambda: {
            "sub": "test-user-1",
            "role": "admin",
            "username": "admin",
        }
        # Bypass rate limiter
        _set_rate_limit_bypass(True)
        yield
        app.dependency_overrides.clear()
        _set_rate_limit_bypass(False)

    @pytest.mark.asyncio
    async def test_returns_metadata_for_existing_symbol(self):
        mock_pool = MagicMock()
        mock_pool.fetchrow = AsyncMock(return_value={
            "symbol": "NSE:RELIANCE",
            "exchange": "NSE",
            "segment": "EQ",
            "lot_size": 1,
            "tick_size": 0.05,
            "circuit_limit_pct": 20.0,
            "sector": "Energy",
            "isin": "INE002A01018",
            "is_active": True,
            "expiry_date": None,
            "strike_price": None,
            "option_type": None,
            "market_cap": 1800000.0,
            "pe_ratio": 28.5,
            "pb_ratio": 2.1,
            "fundamental_sector": "Energy",
        })
        mock_pool.fetch = AsyncMock(return_value=[])

        svc = InstrumentServiceImpl(db_pool=mock_pool)
        app.dependency_overrides[get_instrument_service] = lambda: svc

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            resp = await client.get("/api/v1/instruments/NSE:RELIANCE/metadata")

        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "NSE:RELIANCE"
        assert data["exchange"] == "NSE"
        assert data["segment"] == "EQ"
        assert data["lot_size"] == 1
        assert data["tick_size"] == 0.05
        assert data["circuit_limit_pct"] == 20.0
        assert data["sector"] == "Energy"
        assert data["market_cap"] == 1800000.0
        assert data["pe_ratio"] == 28.5
        assert data["pb_ratio"] == 2.1

    @pytest.mark.asyncio
    async def test_returns_404_for_missing_symbol(self):
        mock_pool = MagicMock()
        mock_pool.fetchrow = AsyncMock(return_value=None)
        mock_pool.fetch = AsyncMock(return_value=[])

        svc = InstrumentServiceImpl(db_pool=mock_pool)
        app.dependency_overrides[get_instrument_service] = lambda: svc

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            resp = await client.get("/api/v1/instruments/NSE:NONEXISTENT/metadata")

        assert resp.status_code == 404
        assert "not found" in resp.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_response_has_all_expected_fields(self):
        mock_pool = MagicMock()
        mock_pool.fetchrow = AsyncMock(return_value={
            "symbol": "NSE:TCS",
            "exchange": "NSE",
            "segment": "EQ",
            "lot_size": 1,
            "tick_size": 0.05,
            "circuit_limit_pct": 20.0,
            "sector": "IT",
            "isin": "INE467B01029",
            "is_active": True,
            "expiry_date": None,
            "strike_price": None,
            "option_type": None,
            "market_cap": None,
            "pe_ratio": None,
            "pb_ratio": None,
            "fundamental_sector": None,
        })
        mock_pool.fetch = AsyncMock(return_value=[])

        svc = InstrumentServiceImpl(db_pool=mock_pool)
        app.dependency_overrides[get_instrument_service] = lambda: svc

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            resp = await client.get("/api/v1/instruments/NSE:TCS/metadata")

        assert resp.status_code == 200
        data = resp.json()
        expected_fields = {
            "symbol", "exchange", "segment", "lot_size", "tick_size",
            "circuit_limit_pct", "sector", "isin", "is_active",
            "market_cap", "pe_ratio", "pb_ratio",
            "expiry_date", "strike_price", "option_type",
        }
        assert expected_fields.issubset(set(data.keys()))
        # Nullable fields should be None when no fundamental data
        assert data["market_cap"] is None
        assert data["pe_ratio"] is None


class TestInstrumentServiceGetMetadata:
    """Unit tests for InstrumentServiceImpl.get_metadata()."""

    @pytest.mark.asyncio
    async def test_returns_none_for_missing_symbol(self):
        mock_pool = MagicMock()
        mock_pool.fetchrow = AsyncMock(return_value=None)

        svc = InstrumentServiceImpl(db_pool=mock_pool)
        result = await svc.get_metadata("NSE:MISSING")
        assert result is None

    @pytest.mark.asyncio
    async def test_maps_db_row_correctly(self):
        mock_pool = MagicMock()
        mock_pool.fetchrow = AsyncMock(return_value={
            "symbol": "NSE:INFY",
            "exchange": "NSE",
            "segment": "EQ",
            "lot_size": 1,
            "tick_size": 0.05,
            "circuit_limit_pct": 20.0,
            "sector": "IT",
            "isin": "INE009A01021",
            "is_active": True,
            "expiry_date": None,
            "strike_price": None,
            "option_type": None,
            "market_cap": 750000.0,
            "pe_ratio": 30.2,
            "pb_ratio": 8.5,
            "fundamental_sector": "Technology",
        })

        svc = InstrumentServiceImpl(db_pool=mock_pool)
        result = await svc.get_metadata("NSE:INFY")
        assert result is not None
        assert result["symbol"] == "NSE:INFY"
        assert result["sector"] == "IT"  # instruments table sector takes precedence
        assert result["market_cap"] == 750000.0

    @pytest.mark.asyncio
    async def test_falls_back_to_fundamental_sector(self):
        """When instruments.sector is empty, use fundamental_data.sector."""
        mock_pool = MagicMock()
        mock_pool.fetchrow = AsyncMock(return_value={
            "symbol": "NSE:WIPRO",
            "exchange": "NSE",
            "segment": "EQ",
            "lot_size": 1,
            "tick_size": 0.05,
            "circuit_limit_pct": 20.0,
            "sector": None,
            "isin": "",
            "is_active": True,
            "expiry_date": None,
            "strike_price": None,
            "option_type": None,
            "market_cap": None,
            "pe_ratio": None,
            "pb_ratio": None,
            "fundamental_sector": "Information Technology",
        })

        svc = InstrumentServiceImpl(db_pool=mock_pool)
        result = await svc.get_metadata("NSE:WIPRO")
        assert result is not None
        assert result["sector"] == "Information Technology"

    @pytest.mark.asyncio
    async def test_derivative_instrument_includes_expiry(self):
        """Derivative instruments should return expiry_date and strike_price."""
        from datetime import date

        mock_pool = MagicMock()
        mock_pool.fetchrow = AsyncMock(return_value={
            "symbol": "NSE:NIFTY24MAR25000CE",
            "exchange": "NSE",
            "segment": "FO",
            "lot_size": 25,
            "tick_size": 0.05,
            "circuit_limit_pct": None,
            "sector": None,
            "isin": "",
            "is_active": True,
            "expiry_date": date(2024, 3, 28),
            "strike_price": 25000.0,
            "option_type": "CE",
            "market_cap": None,
            "pe_ratio": None,
            "pb_ratio": None,
            "fundamental_sector": None,
        })

        svc = InstrumentServiceImpl(db_pool=mock_pool)
        result = await svc.get_metadata("NSE:NIFTY24MAR25000CE")
        assert result is not None
        assert result["segment"] == "FO"
        assert result["lot_size"] == 25
        assert result["strike_price"] == 25000.0
        assert result["option_type"] == "CE"
        assert result["expiry_date"] == "2024-03-28"

"""Tests for FundamentalDataProvider."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.data.fundamental_provider import FundamentalDataProvider, _CACHE_TTL


@pytest.fixture
def provider():
    return FundamentalDataProvider(base_url="http://forge:8000")


@pytest.mark.asyncio
async def test_get_returns_none_when_cache_empty(provider):
    """get() returns None for unknown symbols (no API call if cache was just refreshed)."""
    provider._last_refresh = time.monotonic()  # mark as fresh
    result = await provider.get("UNKNOWN")
    assert result is None


@pytest.mark.asyncio
async def test_get_or_fetch_caches_result(provider):
    """get_or_fetch() calls API and caches the result."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"symbol": "RELIANCE", "pe_ratio": 28.5}

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_resp)
    mock_client.is_closed = False
    provider._client = mock_client

    result = await provider.get_or_fetch("RELIANCE")
    assert result == {"symbol": "RELIANCE", "pe_ratio": 28.5}
    assert provider._cache["RELIANCE"] == result


@pytest.mark.asyncio
async def test_get_or_fetch_returns_cached(provider):
    """get_or_fetch() returns cached value without API call."""
    provider._cache["TCS"] = {"symbol": "TCS", "pe_ratio": 30.0}

    result = await provider.get_or_fetch("TCS")
    assert result == {"symbol": "TCS", "pe_ratio": 30.0}


@pytest.mark.asyncio
async def test_fetch_one_handles_404(provider):
    """404 from API returns None, no crash."""
    mock_resp = MagicMock()
    mock_resp.status_code = 404

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_resp)

    result = await provider._fetch_one(mock_client, "NOSYMBOL")
    assert result is None


@pytest.mark.asyncio
async def test_fetch_one_handles_exception(provider):
    """Network errors return None gracefully."""
    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=Exception("connection refused"))

    result = await provider._fetch_one(mock_client, "RELIANCE")
    assert result is None


@pytest.mark.asyncio
async def test_refresh_updates_timestamp(provider):
    """refresh() updates _last_refresh even with empty cache."""
    mock_client = AsyncMock()
    mock_client.is_closed = False
    provider._client = mock_client

    before = provider._last_refresh
    await provider.refresh()
    assert provider._last_refresh > before


@pytest.mark.asyncio
async def test_refresh_re_fetches_cached_symbols(provider):
    """refresh() re-fetches all symbols currently in cache."""
    provider._cache["INFY"] = {"symbol": "INFY", "pe_ratio": 25.0}

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"symbol": "INFY", "pe_ratio": 26.0}

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_resp)
    mock_client.is_closed = False
    provider._client = mock_client

    await provider.refresh()
    assert provider._cache["INFY"]["pe_ratio"] == 26.0


@pytest.mark.asyncio
async def test_close(provider):
    """close() closes the HTTP client."""
    mock_client = AsyncMock()
    mock_client.is_closed = False
    provider._client = mock_client

    await provider.close()
    mock_client.close.assert_awaited_once()

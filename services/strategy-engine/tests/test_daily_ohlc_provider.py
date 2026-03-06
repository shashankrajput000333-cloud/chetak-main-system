"""Tests for DailyOHLCProvider."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.data.daily_ohlc_provider import DailyCandle, DailyOHLCProvider


def _make_async_cm(return_value):
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=return_value)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


class TestDailyOHLCProvider:
    def test_get_returns_none_when_empty(self) -> None:
        provider = DailyOHLCProvider()
        assert provider.get("NSE:RELIANCE-EQ") is None

    @pytest.mark.asyncio
    async def test_load_populates_cache(self) -> None:
        provider = DailyOHLCProvider()
        conn = AsyncMock()
        conn.fetch = AsyncMock(return_value=[
            {"symbol": "NSE:RELIANCE-EQ", "date": "2026-03-05",
             "o": 2800.0, "h": 2850.0, "l": 2780.0, "c": 2820.0, "v": 5000000},
        ])
        pool = MagicMock()
        pool.acquire.return_value = _make_async_cm(conn)

        await provider.load(pool, ["NSE:RELIANCE-EQ"])

        candle = provider.get("NSE:RELIANCE-EQ")
        assert candle is not None
        assert candle.open == 2800.0
        assert candle.high == 2850.0
        assert candle.low == 2780.0
        assert candle.close == 2820.0
        assert candle.volume == 5000000

    @pytest.mark.asyncio
    async def test_load_skips_when_no_pool(self) -> None:
        provider = DailyOHLCProvider()
        await provider.load(None, ["NSE:RELIANCE-EQ"])
        assert provider.get("NSE:RELIANCE-EQ") is None

    def test_reset_clears_cache(self) -> None:
        provider = DailyOHLCProvider()
        provider._cache["NSE:X-EQ"] = DailyCandle(
            symbol="NSE:X-EQ", date="2026-03-05",
            open=100.0, high=110.0, low=90.0, close=105.0, volume=1000,
        )
        provider.reset()
        assert provider.get("NSE:X-EQ") is None

    @pytest.mark.asyncio
    async def test_load_handles_db_error(self) -> None:
        provider = DailyOHLCProvider()
        conn = AsyncMock()
        conn.fetch = AsyncMock(side_effect=Exception("DB down"))
        pool = MagicMock()
        pool.acquire.return_value = _make_async_cm(conn)

        await provider.load(pool, ["NSE:RELIANCE-EQ"])
        assert provider.get("NSE:RELIANCE-EQ") is None

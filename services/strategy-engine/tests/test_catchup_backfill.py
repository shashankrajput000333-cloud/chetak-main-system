"""Tests for catch-up backfill — today's missed candle detection + insertion."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

IST = timezone(timedelta(hours=5, minutes=30))


class TestCatchupBackfill:
    @pytest.mark.asyncio
    async def test_skips_on_weekend(self):
        """Weekend → no backfill."""
        from src.data.catchup_backfill import catchup_backfill

        sat = datetime(2026, 3, 7, 10, 0, tzinfo=IST)  # Saturday
        with patch("src.data.catchup_backfill.datetime") as mock_dt:
            mock_dt.now.return_value = sat
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)
            result = await catchup_backfill("postgresql://test", ["NSE:RELIANCE"])
        assert result == {}

    @pytest.mark.asyncio
    async def test_skips_before_market_open(self):
        """Before 09:15 → no backfill."""
        from src.data.catchup_backfill import catchup_backfill

        early = datetime(2026, 3, 9, 8, 30, tzinfo=IST)  # Mon 08:30
        with patch("src.data.catchup_backfill.datetime") as mock_dt:
            mock_dt.now.return_value = early
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)
            result = await catchup_backfill("postgresql://test", ["NSE:RELIANCE"])
        assert result == {}

    @pytest.mark.asyncio
    async def test_no_gap_skips_fetch(self):
        """When DB has enough candles, no fetch is triggered."""
        from src.data.catchup_backfill import catchup_backfill

        # Mon 09:30 = 15 min after open → expect ~15 candles
        mon_0930 = datetime(2026, 3, 9, 9, 30, tzinfo=IST)

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value={"cnt": 14})

        mock_apg = MagicMock()
        mock_apg.connect = AsyncMock(return_value=mock_conn)

        with (
            patch("src.data.catchup_backfill.datetime") as mock_dt,
            patch.dict(sys.modules, {"asyncpg": mock_apg}),
        ):
            mock_dt.now.return_value = mon_0930
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)

            result = await catchup_backfill("postgresql://test", ["NSE:RELIANCE"])

        assert result == {"NSE:RELIANCE": 0}
        # Should NOT have called any INSERT
        mock_conn.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_gap_triggers_fetch(self):
        """When DB has few candles, broker fetch is triggered."""
        from src.data.catchup_backfill import catchup_backfill

        # Mon 10:00 = 45 min after open → expect ~45 candles, DB has 5
        mon_1000 = datetime(2026, 3, 9, 10, 0, tzinfo=IST)

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value={"cnt": 5})
        mock_conn.execute = AsyncMock(return_value="INSERT 0 1")
        mock_conn.close = AsyncMock()

        mock_apg = MagicMock()
        mock_apg.connect = AsyncMock(return_value=mock_conn)

        fake_candles = [
            {"date": 1741490100 + i * 60, "open": 100, "high": 101, "low": 99, "close": 100.5, "volume": 1000}
            for i in range(40)
        ]

        with (
            patch("src.data.catchup_backfill.datetime") as mock_dt,
            patch.dict(sys.modules, {"asyncpg": mock_apg}),
            patch("src.data.catchup_backfill._fetch_from_scout", new_callable=AsyncMock, return_value=fake_candles),
        ):
            mock_dt.now.return_value = mon_1000
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)

            result = await catchup_backfill("postgresql://test", ["NSE:RELIANCE"])

        assert result["NSE:RELIANCE"] == 40  # 40 candles inserted

    @pytest.mark.asyncio
    async def test_graceful_on_db_error(self):
        """DB connection failure → returns empty dict, no crash."""
        from src.data.catchup_backfill import catchup_backfill

        mon_1000 = datetime(2026, 3, 9, 10, 0, tzinfo=IST)

        mock_apg = MagicMock()
        mock_apg.connect = AsyncMock(side_effect=ConnectionError("DB down"))

        with (
            patch("src.data.catchup_backfill.datetime") as mock_dt,
            patch.dict(sys.modules, {"asyncpg": mock_apg}),
        ):
            mock_dt.now.return_value = mon_1000
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)

            result = await catchup_backfill("postgresql://test", ["NSE:RELIANCE"])

        assert result == {}

    @pytest.mark.asyncio
    async def test_graceful_on_broker_fetch_error(self):
        """Broker fetch returns empty → 0 inserted, no crash."""
        from src.data.catchup_backfill import catchup_backfill

        mon_1000 = datetime(2026, 3, 9, 10, 0, tzinfo=IST)

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value={"cnt": 0})
        mock_conn.close = AsyncMock()

        mock_apg = MagicMock()
        mock_apg.connect = AsyncMock(return_value=mock_conn)

        with (
            patch("src.data.catchup_backfill.datetime") as mock_dt,
            patch.dict(sys.modules, {"asyncpg": mock_apg}),
            patch("src.data.catchup_backfill._fetch_from_scout", new_callable=AsyncMock, return_value=[]),
        ):
            mock_dt.now.return_value = mon_1000
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)

            result = await catchup_backfill("postgresql://test", ["NSE:RELIANCE"])

        assert result["NSE:RELIANCE"] == 0

    @pytest.mark.asyncio
    async def test_caps_at_market_close(self):
        """After market close, expected candles cap at 15:30 (not now)."""
        from src.data.catchup_backfill import catchup_backfill

        # Mon 17:00 (after market), should cap expected at 15:30-09:15 = 375 min
        mon_1700 = datetime(2026, 3, 9, 17, 0, tzinfo=IST)

        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value={"cnt": 370})
        mock_conn.close = AsyncMock()

        mock_apg = MagicMock()
        mock_apg.connect = AsyncMock(return_value=mock_conn)

        with (
            patch("src.data.catchup_backfill.datetime") as mock_dt,
            patch.dict(sys.modules, {"asyncpg": mock_apg}),
        ):
            mock_dt.now.return_value = mon_1700
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)

            result = await catchup_backfill("postgresql://test", ["NSE:RELIANCE"])

        # 370 out of 375 expected = gap of 5, within tolerance → no fetch
        assert result["NSE:RELIANCE"] == 0

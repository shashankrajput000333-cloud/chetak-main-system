"""Tests for bulk_historical_download task and _store_daily_candles."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

IST = timezone(timedelta(hours=5, minutes=30))


def _make_async_cm(return_value):
    """Create an async context manager that yields return_value."""
    class _ACM:
        async def __aenter__(self):
            return return_value
        async def __aexit__(self, *args):
            pass
    return _ACM()


class TestBulkDownload:
    def test_bulk_download_calls_yahoo_fetcher(self):
        """bulk_historical_download calls fetch_daily_ohlcv and stores candles."""
        from src.tasks.autonomous_tasks import bulk_historical_download

        mock_candles = {
            "NSE:RELIANCE": [
                {"ts": datetime(2025, 1, 2, tzinfo=IST), "open": 100, "high": 105, "low": 98, "close": 103, "volume": 1000000},
            ],
        }

        mock_redis = MagicMock()
        mock_pool = MagicMock()
        mock_conn = AsyncMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        with (
            patch("src.tasks.autonomous_tasks._load_nifty200_symbols", return_value=["NSE:RELIANCE"]),
            patch("src.tasks.autonomous_tasks._get_redis_client", return_value=mock_redis),
            patch("src.data.yahoo_fetcher.fetch_daily_ohlcv", return_value=mock_candles) as mock_fetch,
            patch("src.db.get_shared_pool", new_callable=AsyncMock, return_value=mock_pool),
        ):
            task_self = MagicMock()
            task_self.request.retries = 0
            task_self.max_retries = 2

            result = bulk_historical_download(task_self, years=1, source="yahoo")

        assert result["status"] == "completed"
        assert result["total_symbols"] == 1
        mock_fetch.assert_called_once()

    def test_bulk_download_progress_tracking(self):
        """Redis hash updated with progress during download."""
        from src.tasks.autonomous_tasks import _async_bulk_download

        mock_candles = {
            "NSE:RELIANCE": [
                {"ts": datetime(2025, 1, 2, tzinfo=IST), "open": 100, "high": 105, "low": 98, "close": 103, "volume": 1000000},
            ],
        }

        mock_redis = MagicMock()
        mock_pool = MagicMock()
        mock_conn = AsyncMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        with (
            patch("src.tasks.autonomous_tasks._get_redis_client", return_value=mock_redis),
            patch("src.data.yahoo_fetcher.fetch_daily_ohlcv", return_value=mock_candles),
            patch("src.db.get_shared_pool", new_callable=AsyncMock, return_value=mock_pool),
        ):
            result = asyncio.run(
                _async_bulk_download(
                    symbols=["NSE:RELIANCE"],
                    start_date=date(2024, 1, 1),
                    end_date=date(2025, 1, 1),
                )
            )

        assert result["status"] == "completed"
        # Redis hset should have been called with status updates
        assert mock_redis.hset.call_count >= 3  # initial + per-batch + final

    def test_bulk_download_handles_fetch_error(self):
        """Partial failure continues with remaining symbols."""
        from src.tasks.autonomous_tasks import _async_bulk_download

        mock_redis = MagicMock()
        mock_pool = MagicMock()
        mock_conn = AsyncMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        with (
            patch("src.tasks.autonomous_tasks._get_redis_client", return_value=mock_redis),
            patch("src.data.yahoo_fetcher.fetch_daily_ohlcv", side_effect=Exception("API error")),
            patch("src.db.get_shared_pool", new_callable=AsyncMock, return_value=mock_pool),
        ):
            result = asyncio.run(
                _async_bulk_download(
                    symbols=["NSE:RELIANCE", "NSE:TCS"],
                    start_date=date(2024, 1, 1),
                    end_date=date(2025, 1, 1),
                    batch_size=10,
                )
            )

        assert result["status"] == "completed"
        assert result["failed"] == 2

    def test_bulk_download_stores_candles(self):
        """_store_daily_candles is called for each symbol with data."""
        from src.tasks.autonomous_tasks import _async_bulk_download

        mock_candles = {
            "NSE:RELIANCE": [
                {"ts": datetime(2025, 1, 2, tzinfo=IST), "open": 100, "high": 105, "low": 98, "close": 103, "volume": 1000000},
            ],
            "NSE:TCS": [
                {"ts": datetime(2025, 1, 2, tzinfo=IST), "open": 200, "high": 210, "low": 195, "close": 205, "volume": 500000},
            ],
        }

        mock_redis = MagicMock()
        mock_pool = MagicMock()
        mock_conn = AsyncMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        with (
            patch("src.tasks.autonomous_tasks._get_redis_client", return_value=mock_redis),
            patch("src.data.yahoo_fetcher.fetch_daily_ohlcv", return_value=mock_candles),
            patch("src.db.get_shared_pool", new_callable=AsyncMock, return_value=mock_pool),
            patch("src.tasks.historical_data._store_daily_candles", new_callable=AsyncMock, return_value=1) as mock_store,
        ):
            asyncio.run(
                _async_bulk_download(
                    symbols=["NSE:RELIANCE", "NSE:TCS"],
                    start_date=date(2024, 1, 1),
                    end_date=date(2025, 1, 1),
                )
            )

        assert mock_store.call_count == 2
        stored_symbols = {call.args[1] for call in mock_store.call_args_list}
        assert stored_symbols == {"NSE:RELIANCE", "NSE:TCS"}

    def test_bulk_download_backward_compat(self):
        """Old days/broker params still accepted without error."""
        from src.tasks.autonomous_tasks import bulk_historical_download

        task_self = MagicMock()
        task_self.request.retries = 0
        task_self.max_retries = 2

        # Legacy invocation with non-yahoo source returns stub
        result = bulk_historical_download(task_self, days=180, broker="fyers", source="fyers")
        assert result["status"] == "pending"
        assert result["days"] == 180
        assert result["broker"] == "fyers"


class TestStoreDailyCandles:
    def test_store_daily_candles_upsert(self):
        """_store_daily_candles calls executemany with correct SQL."""
        from src.tasks.historical_data import _store_daily_candles

        mock_conn = AsyncMock()
        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        candles = [
            {"ts": datetime(2025, 1, 2, tzinfo=IST), "open": 100.0, "high": 105.0, "low": 98.0, "close": 103.0, "volume": 1000000},
            {"ts": datetime(2025, 1, 3, tzinfo=IST), "open": 103.0, "high": 107.0, "low": 101.0, "close": 106.0, "volume": 900000},
        ]

        result = asyncio.run(_store_daily_candles(mock_pool, "NSE:RELIANCE", candles))

        assert result == 2
        mock_conn.executemany.assert_called_once()
        sql = mock_conn.executemany.call_args[0][0]
        assert "ohlcv_daily" in sql
        assert "ON CONFLICT (ts, symbol) DO UPDATE" in sql
        # Verify full overwrite (not GREATEST/LEAST)
        assert "GREATEST" not in sql
        assert "LEAST" not in sql

    def test_store_daily_candles_empty(self):
        """Empty candle list returns 0 without DB call."""
        from src.tasks.historical_data import _store_daily_candles

        mock_pool = MagicMock()
        result = asyncio.run(_store_daily_candles(mock_pool, "NSE:RELIANCE", []))
        assert result == 0
        mock_pool.acquire.assert_not_called()

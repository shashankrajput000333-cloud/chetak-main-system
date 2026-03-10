"""Tests for Yahoo Finance historical data fetcher."""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from types import ModuleType
from unittest.mock import MagicMock, patch

IST = timezone(timedelta(hours=5, minutes=30))

# ---------------------------------------------------------------------------
# Stub yfinance if not installed (optional dependency)
# ---------------------------------------------------------------------------
if "yfinance" not in sys.modules:
    _fake_yf = ModuleType("yfinance")
    _fake_yf.download = MagicMock()  # type: ignore[attr-defined]
    sys.modules["yfinance"] = _fake_yf


class TestCanonicalToYahoo:
    def test_canonical_to_yahoo_equity(self):
        """NSE:RELIANCE -> RELIANCE.NS"""
        from src.data.yahoo_fetcher import canonical_to_yahoo

        assert canonical_to_yahoo("NSE:RELIANCE") == "RELIANCE.NS"

    def test_canonical_to_yahoo_index_nifty(self):
        """NSE:NIFTY50 -> ^NSEI"""
        from src.data.yahoo_fetcher import canonical_to_yahoo

        assert canonical_to_yahoo("NSE:NIFTY50") == "^NSEI"

    def test_canonical_to_yahoo_index_niftybank(self):
        """NSE:NIFTYBANK -> ^NSEBANK"""
        from src.data.yahoo_fetcher import canonical_to_yahoo

        assert canonical_to_yahoo("NSE:NIFTYBANK") == "^NSEBANK"

    def test_canonical_to_yahoo_special_chars(self):
        """NSE:M&M -> M%26M.NS"""
        from src.data.yahoo_fetcher import canonical_to_yahoo

        assert canonical_to_yahoo("NSE:M&M") == "M%26M.NS"

    def test_canonical_to_yahoo_already_yahoo(self):
        """RELIANCE.NS passthrough unchanged."""
        from src.data.yahoo_fetcher import canonical_to_yahoo

        assert canonical_to_yahoo("RELIANCE.NS") == "RELIANCE.NS"


class TestYahooToCanonical:
    def test_yahoo_to_canonical_equity(self):
        """RELIANCE.NS -> NSE:RELIANCE"""
        from src.data.yahoo_fetcher import yahoo_to_canonical

        assert yahoo_to_canonical("RELIANCE.NS") == "NSE:RELIANCE"

    def test_yahoo_to_canonical_index(self):
        """^NSEI -> NSE:NIFTY50"""
        from src.data.yahoo_fetcher import yahoo_to_canonical

        assert yahoo_to_canonical("^NSEI") == "NSE:NIFTY50"

    def test_yahoo_to_canonical_special(self):
        """M%26M.NS -> NSE:M&M"""
        from src.data.yahoo_fetcher import yahoo_to_canonical

        assert yahoo_to_canonical("M%26M.NS") == "NSE:M&M"


class TestFetchDailyOHLCV:
    def _make_mock_df(self, rows: int = 3):
        """Create a mock DataFrame mimicking yf.download single-ticker output."""
        import pandas as pd

        dates = pd.date_range("2025-01-01", periods=rows, freq="B", tz=IST)
        data = {
            "Open": [100.0 + i for i in range(rows)],
            "High": [105.0 + i for i in range(rows)],
            "Low": [98.0 + i for i in range(rows)],
            "Close": [103.0 + i for i in range(rows)],
            "Volume": [1000000 + i * 100 for i in range(rows)],
        }
        return pd.DataFrame(data, index=dates)

    def _make_multi_df(self, tickers: list[str], rows: int = 3):
        """Create a mock multi-ticker DataFrame with MultiIndex columns."""
        import pandas as pd

        dates = pd.date_range("2025-01-01", periods=rows, freq="B", tz=IST)
        arrays = []
        for ticker in tickers:
            for col in ["Open", "High", "Low", "Close", "Volume"]:
                arrays.append((ticker, col))

        columns = pd.MultiIndex.from_tuples(arrays)
        data = {}
        for ticker in tickers:
            data[(ticker, "Open")] = [100.0 + i for i in range(rows)]
            data[(ticker, "High")] = [105.0 + i for i in range(rows)]
            data[(ticker, "Low")] = [98.0 + i for i in range(rows)]
            data[(ticker, "Close")] = [103.0 + i for i in range(rows)]
            data[(ticker, "Volume")] = [1000000 + i * 100 for i in range(rows)]

        return pd.DataFrame(data, index=dates, columns=columns)

    @patch("src.data.yahoo_fetcher.time.sleep")
    @patch("yfinance.download")
    def test_fetch_daily_ohlcv_single_symbol(self, mock_download, mock_sleep):
        """Single symbol fetch returns correct candle format."""
        from src.data.yahoo_fetcher import fetch_daily_ohlcv

        mock_download.return_value = self._make_mock_df()

        result = fetch_daily_ohlcv(
            symbols=["NSE:RELIANCE"],
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 10),
        )

        assert "NSE:RELIANCE" in result
        candles = result["NSE:RELIANCE"]
        assert len(candles) == 3
        assert "ts" in candles[0]
        assert "open" in candles[0]
        assert "high" in candles[0]
        assert "low" in candles[0]
        assert "close" in candles[0]
        assert "volume" in candles[0]
        assert isinstance(candles[0]["ts"], datetime)

    @patch("src.data.yahoo_fetcher.time.sleep")
    @patch("yfinance.download")
    def test_fetch_daily_ohlcv_multi_symbol(self, mock_download, mock_sleep):
        """Multi-symbol fetch handles MultiIndex DataFrame correctly."""
        from src.data.yahoo_fetcher import fetch_daily_ohlcv

        mock_download.return_value = self._make_multi_df(["RELIANCE.NS", "TCS.NS"])

        result = fetch_daily_ohlcv(
            symbols=["NSE:RELIANCE", "NSE:TCS"],
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 10),
        )

        assert "NSE:RELIANCE" in result
        assert "NSE:TCS" in result
        assert len(result["NSE:RELIANCE"]) == 3
        assert len(result["NSE:TCS"]) == 3

    @patch("src.data.yahoo_fetcher.time.sleep")
    @patch("yfinance.download")
    def test_fetch_daily_ohlcv_empty_result(self, mock_download, mock_sleep):
        """Empty DataFrame returns empty dict."""
        import pandas as pd

        from src.data.yahoo_fetcher import fetch_daily_ohlcv

        mock_download.return_value = pd.DataFrame()

        result = fetch_daily_ohlcv(
            symbols=["NSE:RELIANCE"],
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 10),
        )

        assert result == {}

    @patch("src.data.yahoo_fetcher.time.sleep")
    @patch("yfinance.download")
    def test_fetch_daily_ohlcv_rate_limiting(self, mock_download, mock_sleep):
        """Sleep called between batches but not after last batch."""
        from src.data.yahoo_fetcher import fetch_daily_ohlcv

        mock_download.return_value = self._make_mock_df()

        # 15 symbols with batch_size=10 -> 2 batches -> 1 sleep
        symbols = [f"NSE:SYM{i}" for i in range(15)]

        fetch_daily_ohlcv(
            symbols=symbols,
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 10),
            batch_size=10,
        )

        # Sleep should be called once (between batch 1 and batch 2)
        assert mock_sleep.call_count == 1
        mock_sleep.assert_called_with(1.5)

    @patch("src.data.yahoo_fetcher.time.sleep")
    @patch("yfinance.download")
    def test_fetch_handles_nan_volume(self, mock_download, mock_sleep):
        """NaN volume is converted to 0."""
        import pandas as pd

        from src.data.yahoo_fetcher import fetch_daily_ohlcv

        dates = pd.date_range("2025-01-01", periods=2, freq="B", tz=IST)
        data = {
            "Open": [100.0, 101.0],
            "High": [105.0, 106.0],
            "Low": [98.0, 99.0],
            "Close": [103.0, 104.0],
            "Volume": [float("nan"), 1000000],
        }
        mock_download.return_value = pd.DataFrame(data, index=dates)

        result = fetch_daily_ohlcv(
            symbols=["NSE:RELIANCE"],
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 10),
        )

        candles = result["NSE:RELIANCE"]
        assert candles[0]["volume"] == 0
        assert candles[1]["volume"] == 1000000


class TestOHLCVValidation:
    @patch("src.data.yahoo_fetcher.time.sleep")
    @patch("yfinance.download")
    def test_high_less_than_low_skipped(self, mock_download, mock_sleep):
        """Candles where High < Low are skipped."""
        import pandas as pd

        from src.data.yahoo_fetcher import fetch_daily_ohlcv

        dates = pd.date_range("2025-01-01", periods=2, freq="B", tz=IST)
        data = {
            "Open": [100.0, 101.0],
            "High": [95.0, 106.0],   # First row: High < Low (invalid)
            "Low": [98.0, 99.0],
            "Close": [103.0, 104.0],
            "Volume": [1000000, 1000000],
        }
        mock_download.return_value = pd.DataFrame(data, index=dates)

        result = fetch_daily_ohlcv(
            symbols=["NSE:RELIANCE"],
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 10),
        )

        # Only the valid candle should remain
        candles = result.get("NSE:RELIANCE", [])
        assert len(candles) == 1
        assert candles[0]["high"] == 106.0

    @patch("src.data.yahoo_fetcher.time.sleep")
    @patch("yfinance.download")
    def test_high_less_than_max_oc_skipped(self, mock_download, mock_sleep):
        """Candles where High < max(Open, Close) are skipped."""
        import pandas as pd

        from src.data.yahoo_fetcher import fetch_daily_ohlcv

        dates = pd.date_range("2025-01-01", periods=2, freq="B", tz=IST)
        data = {
            "Open": [100.0, 101.0],
            "High": [99.0, 106.0],   # First row: High < Open (invalid)
            "Low": [95.0, 99.0],
            "Close": [98.0, 104.0],
            "Volume": [1000000, 1000000],
        }
        mock_download.return_value = pd.DataFrame(data, index=dates)

        result = fetch_daily_ohlcv(
            symbols=["NSE:RELIANCE"],
            start_date=date(2025, 1, 1),
            end_date=date(2025, 1, 10),
        )

        candles = result.get("NSE:RELIANCE", [])
        assert len(candles) == 1
        assert candles[0]["high"] == 106.0

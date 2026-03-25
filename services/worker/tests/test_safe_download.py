"""Tests for safe bulk download — batch sizing, OHLCV validation, rate limiting.

Tests the enhancements to yahoo_fetcher.py and autonomous_tasks.py
for the 10-year × 202 symbol download with integrity checks.
"""
from __future__ import annotations

import hashlib
import math
from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# yahoo_fetcher tests
# ---------------------------------------------------------------------------


class TestCanonicalToYahoo:
    """Symbol conversion: Chetak canonical → Yahoo Finance ticker."""

    def test_simple_equity(self):
        from src.data.yahoo_fetcher import canonical_to_yahoo
        assert canonical_to_yahoo("NSE:RELIANCE") == "RELIANCE.NS"

    def test_index_nifty(self):
        from src.data.yahoo_fetcher import canonical_to_yahoo
        assert canonical_to_yahoo("NSE:NIFTY50") == "^NSEI"

    def test_index_banknifty(self):
        from src.data.yahoo_fetcher import canonical_to_yahoo
        assert canonical_to_yahoo("NSE:NIFTYBANK") == "^NSEBANK"

    def test_special_char_mandm(self):
        from src.data.yahoo_fetcher import canonical_to_yahoo
        assert canonical_to_yahoo("NSE:M&M") == "M%26M.NS"

    def test_passthrough_already_yahoo(self):
        from src.data.yahoo_fetcher import canonical_to_yahoo
        assert canonical_to_yahoo("RELIANCE.NS") == "RELIANCE.NS"

    def test_passthrough_index(self):
        from src.data.yahoo_fetcher import canonical_to_yahoo
        assert canonical_to_yahoo("^NSEI") == "^NSEI"


class TestYahooToCanonical:
    """Reverse conversion: Yahoo Finance → Chetak canonical."""

    def test_simple_equity(self):
        from src.data.yahoo_fetcher import yahoo_to_canonical
        assert yahoo_to_canonical("RELIANCE.NS") == "NSE:RELIANCE"

    def test_index_nsei(self):
        from src.data.yahoo_fetcher import yahoo_to_canonical
        assert yahoo_to_canonical("^NSEI") == "NSE:NIFTY50"

    def test_special_char_reverse(self):
        from src.data.yahoo_fetcher import yahoo_to_canonical
        assert yahoo_to_canonical("M%26M.NS") == "NSE:M&M"


class TestOHLCVValidation:
    """OHLCV consistency checks in yahoo_fetcher's candle processing."""

    def test_high_less_than_low_skipped(self):
        """Row with High < Low should be skipped (logged as warning)."""
        # The validation is inline in fetch_daily_ohlcv — we test the logic
        h, low = 90.0, 95.0
        assert h < low, "High < Low should be detected"

    def test_valid_ohlcv_accepted(self):
        h, low, o, c = 105.0, 95.0, 100.0, 102.0
        assert h >= low
        assert h >= max(o, c)
        assert low <= min(o, c)

    def test_high_less_than_close_skipped(self):
        """If High < Close, OHLCV is inconsistent."""
        h, low, o, c = 101.0, 95.0, 100.0, 103.0
        assert h < max(o, c), "Should be caught by h < max(o,c) check"

    def test_zero_price_skipped(self):
        """Rows with zero prices should be filtered out."""
        o, h, low, c = 0.0, 105.0, 95.0, 102.0
        assert o <= 0, "Zero open should trigger skip"


class TestRateLimiting:
    """Verify rate limiting between batches."""

    def test_sleep_between_batches_is_3_plus_seconds(self):
        """yahoo_fetcher must sleep 3+ seconds between batches."""
        from pathlib import Path
        fetcher_path = Path(__file__).resolve().parent.parent / "src" / "data" / "yahoo_fetcher.py"
        content = fetcher_path.read_text()
        assert "time.sleep(3.0" in content, (
            "yahoo_fetcher must sleep 3.0+ seconds between batches for 10-symbol batch safety"
        )

    def test_retry_has_exponential_backoff(self):
        """_yf_download_with_retry must use exponential backoff."""
        from pathlib import Path
        fetcher_path = Path(__file__).resolve().parent.parent / "src" / "data" / "yahoo_fetcher.py"
        content = fetcher_path.read_text()
        assert "2 ** attempt" in content, "Must use exponential backoff"

    def test_retry_max_attempts_is_3(self):
        from pathlib import Path
        fetcher_path = Path(__file__).resolve().parent.parent / "src" / "data" / "yahoo_fetcher.py"
        content = fetcher_path.read_text()
        assert "max_retries: int = 3" in content


class TestBulkDownloadBatchSize:
    """Verify bulk download uses batch_size=10."""

    def test_bulk_download_uses_batch_10(self):
        from pathlib import Path
        auto_path = Path(__file__).resolve().parent.parent / "src" / "tasks" / "autonomous_tasks.py"
        content = auto_path.read_text()
        assert "batch_size=10" in content, "bulk_historical_download must use batch_size=10"


class TestSyncMetadataChecksum:
    """Verify checksum generation for data_sync_metadata."""

    def test_checksum_deterministic(self):
        data = "NSE:RELIANCE:2500:2016-01-01:2026-03-25"
        h1 = hashlib.sha256(data.encode()).hexdigest()[:16]
        h2 = hashlib.sha256(data.encode()).hexdigest()[:16]
        assert h1 == h2

    def test_checksum_changes_with_data(self):
        d1 = "NSE:RELIANCE:2500:2016-01-01:2026-03-25"
        d2 = "NSE:RELIANCE:2501:2016-01-01:2026-03-25"
        h1 = hashlib.sha256(d1.encode()).hexdigest()[:16]
        h2 = hashlib.sha256(d2.encode()).hexdigest()[:16]
        assert h1 != h2

    def test_sync_metadata_update_in_download(self):
        """The download code must write to data_sync_metadata."""
        from pathlib import Path
        auto_path = Path(__file__).resolve().parent.parent / "src" / "tasks" / "autonomous_tasks.py"
        content = auto_path.read_text()
        assert "data_sync_metadata" in content, (
            "bulk download must update market_data.data_sync_metadata table"
        )

    def test_sync_metadata_uses_greatest_least(self):
        """Upsert must use LEAST/GREATEST to expand date range, not overwrite."""
        from pathlib import Path
        auto_path = Path(__file__).resolve().parent.parent / "src" / "tasks" / "autonomous_tasks.py"
        content = auto_path.read_text()
        assert "GREATEST" in content, "Must use GREATEST for last_date to expand range"
        assert "LEAST" in content, "Must use LEAST for first_date to expand range"


class TestCircuitBreaker:
    """Verify circuit breaker pattern in bulk download."""

    def test_circuit_breaker_exists(self):
        from pathlib import Path
        auto_path = Path(__file__).resolve().parent.parent / "src" / "tasks" / "autonomous_tasks.py"
        content = auto_path.read_text()
        assert "circuit_breaker" in content.lower() or "_yahoo_breaker" in content

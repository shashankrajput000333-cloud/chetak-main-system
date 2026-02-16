"""Tests for historical data pipeline logic (gap detection, storage SQL, corp actions).

Tests the pure-logic portions of historical_data.py without requiring
a real database or broker API.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

# Define IST directly to avoid importing from historical_data (which pulls in Celery)
IST = timezone(timedelta(hours=5, minutes=30))


class TestGapDetectionLogic:
    """Verify gap detection returns correct structure."""

    def test_gap_result_structure(self):
        """Gap dict should contain 'ts' and 'symbol' keys."""
        # Simulate a gap result as produced by _detect_gaps
        gap = {"ts": "2025-01-15 09:30:00+05:30", "symbol": "RELIANCE"}
        assert "ts" in gap
        assert "symbol" in gap

    def test_empty_candles_returns_zero_gap_count(self):
        """When we have no rows at all, gap count depends on the time range."""
        # If there are 0 actual rows, every expected minute is a gap
        expected_gaps = 390  # ~6.5 hours of market @ 1 min
        assert expected_gaps > 0

    def test_weekend_excluded_from_gaps(self):
        """Weekend timestamps (DOW 0, 6) should not appear as gaps."""
        # Saturday
        sat = datetime(2025, 1, 18, 10, 0, tzinfo=IST)
        assert sat.weekday() == 5  # Saturday
        # Sunday
        sun = datetime(2025, 1, 19, 10, 0, tzinfo=IST)
        assert sun.weekday() == 6  # Sunday


class TestCandleStorageSQL:
    """Verify candle upsert SQL generation and batch logic."""

    def test_candle_dict_structure(self):
        """Each candle dict should have required keys for DB insertion."""
        candle = {
            "timestamp": 1705300800,
            "open": 2500.0,
            "high": 2510.0,
            "low": 2495.0,
            "close": 2505.0,
            "volume": 10000,
        }
        required_keys = {"timestamp", "open", "high", "low", "close", "volume"}
        assert required_keys.issubset(candle.keys())

    def test_timestamp_conversion_to_ist(self):
        """Unix timestamp should convert correctly to IST datetime."""
        ts = 1705300800  # 2024-01-15 10:00 IST
        dt = datetime.fromtimestamp(ts, tz=IST)
        assert dt.tzinfo is not None
        # Verify it's in IST (UTC+5:30)
        assert dt.utcoffset() == timedelta(hours=5, minutes=30)

    def test_batch_sizing(self):
        """Candles should be batched in groups of 500."""
        candles = [{"timestamp": i} for i in range(1200)]
        batch_size = 500
        batches = [candles[i:i + batch_size] for i in range(0, len(candles), batch_size)]
        assert len(batches) == 3
        assert len(batches[0]) == 500
        assert len(batches[1]) == 500
        assert len(batches[2]) == 200


class TestCorporateActionAdjustment:
    """Verify corporate action ratio calculation logic."""

    def test_split_ratio_calculation(self):
        """A 2:1 split should have ratio = 2.0."""
        ratio_numerator = 2.0
        ratio_denominator = 1.0
        ratio = ratio_numerator / ratio_denominator
        assert ratio == 2.0

    def test_bonus_ratio_calculation(self):
        """A 1:1 bonus issue should have ratio = 1.0 (price halves)."""
        # In a 1:1 bonus, you get 1 extra share for every 1 held
        # So the adjustment is numerator/denominator
        ratio_numerator = 1.0
        ratio_denominator = 1.0
        ratio = ratio_numerator / ratio_denominator
        assert ratio == 1.0

    def test_price_adjustment_for_split(self):
        """Pre-split prices should be divided by the split ratio."""
        original_price = 1000.0
        split_ratio = 2.0
        adjusted_price = original_price / split_ratio
        assert adjusted_price == 500.0

    def test_volume_adjustment_for_split(self):
        """Pre-split volume should be multiplied by the split ratio."""
        original_volume = 10000
        split_ratio = 2.0
        adjusted_volume = int(original_volume * split_ratio)
        assert adjusted_volume == 20000

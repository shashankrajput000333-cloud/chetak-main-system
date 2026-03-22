"""Integration tests: verify clock.py wiring is consumed end-to-end."""
from __future__ import annotations

import re
import time
from datetime import UTC, date, datetime, timedelta

import pytest

from chetak_config_common.clock import (
    epoch_ms_to_utc,
    floor_to_interval,
    now_ms,
    parse_iso_utc,
    reset_clock,
    set_clock,
    to_ist_date_str,
    trading_day_end_ms,
    trading_day_start_ms,
    utc_to_epoch_ms,
)

# ===========================================================================
# TestClockFunctions
# ===========================================================================


class TestClockFunctions:
    """Verify core clock helpers return correct values."""

    def test_now_ms_returns_current_epoch_ms(self) -> None:
        """now_ms() should be within 100ms of time.time() * 1000."""
        expected = int(time.time() * 1_000)
        actual = now_ms()
        assert abs(actual - expected) < 100, (
            f"now_ms() drifted too far: {actual} vs expected ~{expected}"
        )

    def test_epoch_ms_roundtrip(self) -> None:
        """utc_to_epoch_ms(epoch_ms_to_utc(ms)) must equal the original ms."""
        ms = 1_711_094_700_000  # 2024-03-22 09:45:00 UTC
        roundtripped = utc_to_epoch_ms(epoch_ms_to_utc(ms))
        assert roundtripped == ms, (
            f"Roundtrip failed: {ms} -> {roundtripped}"
        )

    def test_clock_injection_freezes_time(self) -> None:
        """set_clock() should freeze now_ms() to the injected value."""
        frozen_seconds = 1_700_000.0
        set_clock(lambda: frozen_seconds)
        try:
            assert now_ms() == 1_700_000_000
        finally:
            reset_clock()

        # Verify reset: now_ms() should be close to real time again
        assert abs(now_ms() - int(time.time() * 1_000)) < 200

    def test_floor_to_interval_1m(self) -> None:
        """floor_to_interval with 60_000ms (1 minute) interval."""
        assert floor_to_interval(123_456_789, 60_000) == 123_420_000


# ===========================================================================
# TestISOParsing
# ===========================================================================


class TestISOParsing:
    """Verify ISO-8601 parsing handles all common formats."""

    def test_parse_naive_assumes_utc(self) -> None:
        """Naive ISO string (no timezone) should be treated as UTC."""
        dt = parse_iso_utc("2026-03-22T09:15:00")
        assert dt.tzinfo is not None
        assert dt.tzinfo == UTC

    def test_parse_z_suffix(self) -> None:
        """'Z' suffix should produce UTC-aware datetime."""
        dt = parse_iso_utc("2026-03-22T09:15:00Z")
        assert dt.tzinfo is not None
        assert dt.tzinfo == UTC

    def test_parse_ist_offset_converts_to_utc(self) -> None:
        """IST (+05:30) string should be converted to equivalent UTC."""
        # 14:45 IST = 09:15 UTC
        dt_ist = parse_iso_utc("2026-03-22T14:45:00+05:30")
        dt_utc = parse_iso_utc("2026-03-22T09:15:00Z")
        assert dt_ist == dt_utc, (
            f"IST 14:45 ({dt_ist}) should equal UTC 09:15 ({dt_utc})"
        )


# ===========================================================================
# TestISTDisplay
# ===========================================================================


class TestISTDisplay:
    """Verify IST display formatting."""

    def test_ist_date_str_format(self) -> None:
        """to_ist_date_str() output must match YYYY-MM-DD format."""
        result = to_ist_date_str(now_ms())
        assert re.match(r"\d{4}-\d{2}-\d{2}$", result), (
            f"to_ist_date_str() returned unexpected format: {result!r}"
        )

    def test_ist_date_str_midnight_rollover(self) -> None:
        """23:30 UTC on Mar 22 = 05:00 IST on Mar 23 (next day)."""
        dt_utc = datetime(2026, 3, 22, 23, 30, tzinfo=UTC)
        ms = int(dt_utc.timestamp() * 1_000)
        result = to_ist_date_str(ms)
        assert result == "2026-03-23", (
            f"Expected 2026-03-23 (IST next day), got {result}"
        )


# ===========================================================================
# TestTradingDayBounds
# ===========================================================================


class TestTradingDayBounds:
    """Verify trading day start/end computation."""

    def test_trading_day_duration_6_25_hours(self) -> None:
        """NSE trading session: 09:15 to 15:30 IST = 6 hours 15 minutes."""
        d = date(2026, 3, 23)  # Monday
        start = trading_day_start_ms(d)
        end = trading_day_end_ms(d)
        duration_hours = (end - start) / 3_600_000
        assert duration_hours == 6.25, (
            f"Trading day duration should be 6.25 hours, got {duration_hours}"
        )

    def test_start_before_end(self) -> None:
        """trading_day_start_ms < trading_day_end_ms for any weekday."""
        # Check multiple weekdays
        for offset in range(5):  # Mon-Fri
            d = date(2026, 3, 23) + timedelta(days=offset)
            start = trading_day_start_ms(d)
            end = trading_day_end_ms(d)
            assert start < end, (
                f"start ({start}) >= end ({end}) for {d}"
            )


# ===========================================================================
# TestDataFrameCompat
# ===========================================================================


class TestDataFrameCompat:
    """Verify DataFrame timezone compatibility utilities."""

    def test_ensure_tz_naive_strips_utc(self) -> None:
        """ensure_tz_naive() should strip UTC timezone from datetime column."""
        pd = pytest.importorskip("pandas")

        from chetak_config_common.df_compat import ensure_tz_naive

        df = pd.DataFrame({
            "ts": pd.to_datetime(
                ["2026-03-22T09:15:00", "2026-03-22T09:16:00"],
                utc=True,
            ),
            "value": [100.0, 101.0],
        })
        # Verify input is tz-aware
        assert df["ts"].dt.tz is not None

        result = ensure_tz_naive(df, "ts")

        # Output should be tz-naive
        assert result["ts"].dt.tz is None
        # Original should be unchanged
        assert df["ts"].dt.tz is not None
        # Values should be preserved
        assert len(result) == 2

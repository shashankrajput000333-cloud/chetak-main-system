"""Tests for canonical clock module — institutional-grade timestamp utilities."""
from __future__ import annotations

import time
from datetime import UTC, date, datetime

import pytest

from chetak_config_common.clock import (
    IST,
    MARKET_CLOSE_IST,
    MARKET_OPEN_IST,
    elapsed_ns,
    epoch_ms_to_utc,
    floor_to_interval,
    iso_to_epoch_ms,
    now_ms,
    now_utc,
    parse_iso_utc,
    reset_clock,
    set_clock,
    to_ist_date_str,
    to_ist_datetime_str,
    trading_day_bucket_sql,
    trading_day_end_ms,
    trading_day_start_ms,
    utc_to_epoch_ms,
)

# ── Constants sanity ──────────────────────────────────────────────


class TestConstants:
    def test_ist_offset(self) -> None:
        assert IST.utcoffset(None) is not None
        total_seconds = IST.utcoffset(None).total_seconds()  # type: ignore[union-attr]
        assert total_seconds == 5 * 3600 + 30 * 60  # 19800s

    def test_market_open(self) -> None:
        assert MARKET_OPEN_IST.hour == 9
        assert MARKET_OPEN_IST.minute == 15

    def test_market_close(self) -> None:
        assert MARKET_CLOSE_IST.hour == 15
        assert MARKET_CLOSE_IST.minute == 30


# ── Now functions ────────────────────────────────────────────────


class TestNowFunctions:
    def test_now_ms_in_ms_range(self) -> None:
        """now_ms() should return milliseconds, not seconds or microseconds."""
        ts = now_ms()
        # Must be 13 digits (ms since epoch)
        assert 1_500_000_000_000 < ts < 3_000_000_000_000

    def test_now_utc_is_tz_aware(self) -> None:
        dt = now_utc()
        assert dt.tzinfo is not None
        assert dt.tzinfo == UTC

    def test_elapsed_ns_is_monotonic(self) -> None:
        a = elapsed_ns()
        b = elapsed_ns()
        assert b >= a

    def test_now_ms_uses_injectable_clock(self) -> None:
        set_clock(lambda: 1700000000.0)
        try:
            assert now_ms() == 1_700_000_000_000
        finally:
            reset_clock()


# ── Conversions ──────────────────────────────────────────────────


class TestConversions:
    def test_epoch_ms_roundtrip(self) -> None:
        """epoch_ms -> datetime -> epoch_ms should be lossless."""
        ms = 1_711_094_400_000  # 2024-03-22 12:00:00 UTC
        dt = epoch_ms_to_utc(ms)
        assert utc_to_epoch_ms(dt) == ms

    def test_datetime_roundtrip(self) -> None:
        """datetime -> epoch_ms -> datetime should be lossless (to ms precision)."""
        dt = datetime(2026, 3, 22, 9, 15, 0, tzinfo=UTC)
        ms = utc_to_epoch_ms(dt)
        dt2 = epoch_ms_to_utc(ms)
        assert dt2 == dt

    def test_epoch_ms_to_utc_is_aware(self) -> None:
        dt = epoch_ms_to_utc(1_711_094_400_000)
        assert dt.tzinfo == UTC

    def test_naive_datetime_rejected(self) -> None:
        naive = datetime(2026, 3, 22, 9, 15, 0)  # No tzinfo
        with pytest.raises(ValueError, match="naive"):
            utc_to_epoch_ms(naive)

    def test_bounds_too_small_seconds(self) -> None:
        """Passing seconds instead of milliseconds should be caught."""
        seconds_epoch = 1_700_000_000  # Looks like seconds
        with pytest.raises(ValueError, match="range"):
            epoch_ms_to_utc(seconds_epoch)

    def test_bounds_too_large_nanos(self) -> None:
        """Passing nanoseconds instead of milliseconds should be caught."""
        nano_epoch = 1_700_000_000_000_000_000
        with pytest.raises(ValueError, match="range"):
            epoch_ms_to_utc(nano_epoch)

    def test_negative_rejected(self) -> None:
        with pytest.raises(ValueError, match="range"):
            epoch_ms_to_utc(-1)

    def test_zero_rejected(self) -> None:
        with pytest.raises(ValueError, match="range"):
            epoch_ms_to_utc(0)


# ── Parse ISO UTC ────────────────────────────────────────────────


class TestParseIsoUtc:
    def test_naive_string_assumed_utc(self) -> None:
        dt = parse_iso_utc("2026-03-22T09:15:00")
        assert dt.tzinfo == UTC
        assert dt.hour == 9

    def test_z_suffix(self) -> None:
        dt = parse_iso_utc("2026-03-22T09:15:00Z")
        assert dt.tzinfo == UTC
        assert dt.hour == 9

    def test_utc_offset(self) -> None:
        dt = parse_iso_utc("2026-03-22T09:15:00+00:00")
        assert dt.tzinfo == UTC
        assert dt.hour == 9

    def test_ist_offset_converted(self) -> None:
        """IST +05:30 should be converted to UTC."""
        dt = parse_iso_utc("2026-03-22T14:45:00+05:30")
        assert dt.tzinfo == UTC
        assert dt.hour == 9
        assert dt.minute == 15

    def test_date_only(self) -> None:
        dt = parse_iso_utc("2026-03-22")
        assert dt.tzinfo == UTC
        assert dt.hour == 0
        assert dt.minute == 0
        assert dt.day == 22

    def test_garbage_raises(self) -> None:
        with pytest.raises(ValueError):
            parse_iso_utc("not-a-date")

    def test_all_produce_utc(self) -> None:
        """Every valid input format should produce UTC-aware output."""
        inputs = [
            "2026-03-22T09:15:00",
            "2026-03-22T09:15:00Z",
            "2026-03-22T09:15:00+00:00",
            "2026-03-22",
        ]
        for s in inputs:
            dt = parse_iso_utc(s)
            assert dt.tzinfo == UTC, f"Failed for input: {s}"


# ── ISO to epoch ms ──────────────────────────────────────────────


class TestIsoToEpochMs:
    def test_iso_to_epoch_ms_roundtrip(self) -> None:
        ms = iso_to_epoch_ms("2026-03-22T09:15:00Z")
        dt = epoch_ms_to_utc(ms)
        assert dt.year == 2026
        assert dt.month == 3
        assert dt.day == 22
        assert dt.hour == 9
        assert dt.minute == 15


# ── IST Display ──────────────────────────────────────────────────


class TestISTDisplay:
    def test_midnight_rollover(self) -> None:
        """23:30 UTC should be next day 05:00 IST (date rolls forward)."""
        # 2026-03-22 23:30:00 UTC
        dt = datetime(2026, 3, 22, 23, 30, 0, tzinfo=UTC)
        ms = utc_to_epoch_ms(dt)
        assert to_ist_date_str(ms) == "2026-03-23"  # Next day in IST

    def test_market_open_boundary(self) -> None:
        """09:15 IST = 03:45 UTC on same day."""
        dt = datetime(2026, 3, 22, 3, 45, 0, tzinfo=UTC)
        ms = utc_to_epoch_ms(dt)
        assert to_ist_datetime_str(ms) == "2026-03-22 09:15:00"

    def test_market_close_boundary(self) -> None:
        """15:30 IST = 10:00 UTC on same day."""
        dt = datetime(2026, 3, 22, 10, 0, 0, tzinfo=UTC)
        ms = utc_to_epoch_ms(dt)
        assert to_ist_datetime_str(ms) == "2026-03-22 15:30:00"

    def test_known_timestamp(self) -> None:
        """Known epoch-ms value should produce expected IST string."""
        # 2026-01-01 00:00:00 UTC = 2026-01-01 05:30:00 IST
        ms = 1_767_225_600_000  # 2026-01-01 00:00:00 UTC
        assert to_ist_date_str(ms) == "2026-01-01"
        assert to_ist_datetime_str(ms) == "2026-01-01 05:30:00"


# ── Candle bucketing ─────────────────────────────────────────────


class TestCandleBucketing:
    def test_1m_floor(self) -> None:
        ts = 1_711_094_432_789  # Some arbitrary ms
        floored = floor_to_interval(ts, 60_000)
        assert floored % 60_000 == 0
        assert floored <= ts
        assert ts - floored < 60_000

    def test_5m_floor(self) -> None:
        ts = 1_711_094_432_789
        floored = floor_to_interval(ts, 300_000)
        assert floored % 300_000 == 0
        assert floored <= ts

    def test_15m_floor(self) -> None:
        ts = 1_711_094_432_789
        floored = floor_to_interval(ts, 900_000)
        assert floored % 900_000 == 0
        assert floored <= ts


# ── Trading day bounds ───────────────────────────────────────────


class TestTradingDayBounds:
    def test_start_is_0915_ist(self) -> None:
        d = date(2026, 3, 22)
        start_ms = trading_day_start_ms(d)
        dt = epoch_ms_to_utc(start_ms)
        # 09:15 IST = 03:45 UTC
        assert dt.hour == 3
        assert dt.minute == 45
        assert dt.second == 0

    def test_end_is_1530_ist(self) -> None:
        d = date(2026, 3, 22)
        end_ms = trading_day_end_ms(d)
        dt = epoch_ms_to_utc(end_ms)
        # 15:30 IST = 10:00 UTC
        assert dt.hour == 10
        assert dt.minute == 0
        assert dt.second == 0

    def test_start_before_end(self) -> None:
        d = date(2026, 3, 22)
        assert trading_day_start_ms(d) < trading_day_end_ms(d)

    def test_known_date_values(self) -> None:
        """Verify against manually computed epoch-ms for 2026-01-01."""
        d = date(2026, 1, 1)
        start = trading_day_start_ms(d)
        # 2026-01-01 09:15:00 IST = 2026-01-01 03:45:00 UTC
        dt = epoch_ms_to_utc(start)
        assert dt.year == 2026
        assert dt.month == 1
        assert dt.day == 1
        assert dt.hour == 3
        assert dt.minute == 45


# ── SQL helper ───────────────────────────────────────────────────


class TestTradingDayBucketSql:
    def test_returns_sql_fragment(self) -> None:
        sql = trading_day_bucket_sql()
        assert "Asia/Kolkata" in sql
        assert "AT TIME ZONE" in sql


# ── Clock injection ──────────────────────────────────────────────


class TestClockInjection:
    def test_set_clock_freezes(self) -> None:
        frozen = 1_700_000_000.0
        set_clock(lambda: frozen)
        try:
            ts1 = now_ms()
            ts2 = now_ms()
            assert ts1 == ts2 == 1_700_000_000_000
        finally:
            reset_clock()

    def test_reset_clock_restores(self) -> None:
        set_clock(lambda: 1_700_000_000.0)
        reset_clock()
        # After reset, should use real time
        ts = now_ms()
        assert ts != 1_700_000_000_000
        assert ts > 1_700_000_000_000  # Current time is past 2023

    def test_now_ms_uses_injected(self) -> None:
        """Multiple calls with advancing clock should produce different values."""
        counter = {"v": 1_700_000_000.0}

        def advancing() -> float:
            counter["v"] += 1.0
            return counter["v"]

        set_clock(advancing)
        try:
            a = now_ms()
            b = now_ms()
            assert b > a
            assert b - a == 1_000  # 1 second = 1000 ms
        finally:
            reset_clock()


# ── Edge cases ───────────────────────────────────────────────────


class TestEdgeCases:
    def test_year_2038_accepted(self) -> None:
        """Year 2038 epoch-ms must be valid (32-bit overflow is irrelevant in Python)."""
        ms_2038 = 2_145_916_800_000  # 2037-12-31 roughly
        dt = epoch_ms_to_utc(ms_2038)
        assert dt.year == 2037 or dt.year == 2038  # Boundary

    def test_seconds_epoch_rejected(self) -> None:
        """Passing int(time.time()) directly (seconds) should fail."""
        seconds = int(time.time())
        with pytest.raises(ValueError, match="range"):
            epoch_ms_to_utc(seconds)

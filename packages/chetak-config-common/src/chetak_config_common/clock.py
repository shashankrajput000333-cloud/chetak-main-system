"""Canonical clock module -- institutional-grade timestamp utilities.

Every service imports time utilities from here. NEVER use:
- datetime.utcnow() (deprecated Python 3.12)
- int(time.time() * 1000) inline
- IST = timezone(timedelta(hours=5, minutes=30)) inline

Import pattern::

    from chetak_config_common.clock import now_ms, IST, parse_iso_utc
"""
from __future__ import annotations

import calendar
import time as _time
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Final, NewType

# ---------------------------------------------------------------------------
# Type alias — zero-cost at runtime, visible in type checkers
# ---------------------------------------------------------------------------

EpochMs = NewType("EpochMs", int)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

IST: Final[timezone] = timezone(timedelta(hours=5, minutes=30))
"""Indian Standard Time (UTC+05:30)."""

MARKET_OPEN_IST: Final[time] = time(9, 15)
"""NSE market open: 09:15 IST."""

MARKET_CLOSE_IST: Final[time] = time(15, 30)
"""NSE market close: 15:30 IST."""

RISK_FREE_RATE: Final[float] = 0.07
"""India 10-year G-Sec yield ~7%. Used for Sharpe ratio, Black-Scholes, DCF.
Centralized here to prevent the 0.06 vs 0.07 inconsistency found in 2026-03-25 audit.
Import: ``from chetak_config_common.clock import RISK_FREE_RATE``."""

TRADING_DAYS_PER_YEAR: Final[int] = 252
"""NSE trading days per year. For annualized metrics (Sharpe, return)."""

_IST_OFFSET_S: Final[int] = 5 * 3600 + 30 * 60  # 19800 seconds
_IST_OFFSET_MS: Final[int] = _IST_OFFSET_S * 1000  # 19800000 ms

_MIN_VALID_MS: Final[int] = 1_577_836_800_000  # 2020-01-01 00:00:00 UTC
_MAX_VALID_MS: Final[int] = 2_524_608_000_000  # 2050-01-01 00:00:00 UTC

# ---------------------------------------------------------------------------
# Injectable clock (for deterministic tests)
# ---------------------------------------------------------------------------

_clock: Callable[[], float] = _time.time


def set_clock(fn: Callable[[], float]) -> None:
    """Inject a custom clock function (for tests). NOT thread-safe."""
    global _clock
    _clock = fn


def reset_clock() -> None:
    """Restore the default system clock."""
    global _clock
    _clock = _time.time


# ---------------------------------------------------------------------------
# Now helpers
# ---------------------------------------------------------------------------


def now_ms() -> int:
    """Current wall-clock time in epoch milliseconds.

    Uses the injectable ``_clock`` so tests can freeze time.
    """
    return int(_clock() * 1_000)


def now_utc() -> datetime:
    """Current wall-clock time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def elapsed_ns() -> int:
    """Monotonic nanoseconds -- for duration measurement only, NOT timestamps."""
    return _time.monotonic_ns()


# ---------------------------------------------------------------------------
# Epoch-ms <-> datetime conversions
# ---------------------------------------------------------------------------


def _validate_epoch_ms(ms: int) -> None:
    """Raise ValueError if *ms* is outside [2020, 2050) epoch-ms range."""
    if ms < _MIN_VALID_MS or ms >= _MAX_VALID_MS:
        raise ValueError(
            f"epoch_ms {ms} outside valid range "
            f"[{_MIN_VALID_MS}, {_MAX_VALID_MS}). "
            "Did you pass seconds or nanoseconds instead of milliseconds?"
        )


def epoch_ms_to_utc(ms: int) -> datetime:
    """Convert epoch milliseconds to a timezone-aware UTC datetime.

    Raises ``ValueError`` if *ms* is outside [2020-01-01, 2050-01-01).
    This catches the common mistake of passing seconds or nanoseconds.
    """
    _validate_epoch_ms(ms)
    return datetime.fromtimestamp(ms / 1_000, tz=UTC)


def utc_to_epoch_ms(dt: datetime) -> int:
    """Convert a timezone-aware datetime to epoch milliseconds.

    Raises ``ValueError`` if *dt* is naive (no ``tzinfo``).
    """
    if dt.tzinfo is None:
        raise ValueError(
            "Cannot convert naive datetime to epoch_ms. "
            "Attach timezone first (e.g. dt.replace(tzinfo=timezone.utc))."
        )
    return int(dt.timestamp() * 1_000)


# ---------------------------------------------------------------------------
# ISO-8601 parsing
# ---------------------------------------------------------------------------


def parse_iso_utc(s: str) -> datetime:
    """Parse an ISO-8601 string and return a UTC-aware datetime.

    Handles:
    - Naive strings (assumed UTC): ``"2026-03-22T09:15:00"``
    - ``Z`` suffix: ``"2026-03-22T09:15:00Z"``
    - ``+00:00`` offset: ``"2026-03-22T09:15:00+00:00"``
    - ``+05:30`` offset (converted to UTC): ``"2026-03-22T14:45:00+05:30"``
    - Date-only: ``"2026-03-22"`` (midnight UTC)

    Raises ``ValueError`` on unparseable input.
    """
    # Handle Z suffix (Python's fromisoformat does not accept "Z" before 3.11,
    # but we target 3.12+ where it does. Keep explicit handling for clarity.)
    cleaned = s.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"

    try:
        # Try full datetime parse first
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        # Try date-only parse
        try:
            d = date.fromisoformat(cleaned)
            dt = datetime(d.year, d.month, d.day, tzinfo=UTC)
            return dt
        except ValueError:
            raise ValueError(f"Cannot parse ISO-8601 string: {s!r}") from None

    # Ensure UTC
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    else:
        dt = dt.astimezone(UTC)

    return dt


def iso_to_epoch_ms(s: str) -> int:
    """Parse ISO-8601 string and return epoch milliseconds.

    Convenience wrapper: ``utc_to_epoch_ms(parse_iso_utc(s))``.
    """
    return utc_to_epoch_ms(parse_iso_utc(s))


# ---------------------------------------------------------------------------
# IST display (fast path — avoids datetime allocation)
# ---------------------------------------------------------------------------


def to_ist_date_str(epoch_ms: int) -> str:
    """Convert epoch-ms to ``"YYYY-MM-DD"`` in IST.

    Uses ``time.gmtime()`` on IST-shifted epoch to avoid datetime allocation
    for hot-path logging/display.
    """
    ist_seconds = epoch_ms / 1_000 + _IST_OFFSET_S
    t = _time.gmtime(ist_seconds)
    return f"{t.tm_year:04d}-{t.tm_mon:02d}-{t.tm_mday:02d}"


def to_ist_datetime_str(epoch_ms: int) -> str:
    """Convert epoch-ms to ``"YYYY-MM-DD HH:MM:SS"`` in IST.

    Uses ``time.gmtime()`` on IST-shifted epoch to avoid datetime allocation.
    """
    ist_seconds = epoch_ms / 1_000 + _IST_OFFSET_S
    t = _time.gmtime(ist_seconds)
    return (
        f"{t.tm_year:04d}-{t.tm_mon:02d}-{t.tm_mday:02d} "
        f"{t.tm_hour:02d}:{t.tm_min:02d}:{t.tm_sec:02d}"
    )


# ---------------------------------------------------------------------------
# Candle bucketing
# ---------------------------------------------------------------------------


def floor_to_interval(epoch_ms: int, interval_ms: int) -> int:
    """Floor *epoch_ms* to the nearest lower multiple of *interval_ms*.

    Common intervals: 60_000 (1m), 300_000 (5m), 900_000 (15m).
    """
    return (epoch_ms // interval_ms) * interval_ms


# ---------------------------------------------------------------------------
# Trading day bounds
# ---------------------------------------------------------------------------


def trading_day_start_ms(d: date) -> int:
    """Epoch-ms of 09:15:00 IST on the given date.

    Uses ``calendar.timegm`` for a pure-stdlib UTC conversion.
    """
    # 09:15 IST = (9*60 + 15 - 330) minutes from midnight UTC
    # = (555 - 330) = 225 minutes = 3h 45m
    utc_minutes_total = (9 * 60 + 15) - (5 * 60 + 30)  # 225
    h, m = divmod(utc_minutes_total, 60)  # 3, 45

    epoch_s = calendar.timegm((d.year, d.month, d.day, h, m, 0, 0, 0, 0))
    return epoch_s * 1_000


def trading_day_end_ms(d: date) -> int:
    """Epoch-ms of 15:30:00 IST on the given date.

    Uses ``calendar.timegm`` for a pure-stdlib UTC conversion.
    """
    # 15:30 IST = (15*60 + 30 - 330) = 600 minutes = 10h 00m UTC
    utc_minutes_total = (15 * 60 + 30) - (5 * 60 + 30)  # 600
    h, m = divmod(utc_minutes_total, 60)  # 10, 0

    epoch_s = calendar.timegm((d.year, d.month, d.day, h, m, 0, 0, 0, 0))
    return epoch_s * 1_000


# ---------------------------------------------------------------------------
# SQL helper
# ---------------------------------------------------------------------------


def trading_day_bucket_sql() -> str:
    """Return SQL fragment for IST timezone conversion in TimescaleDB queries.

    Usage::

        f"SELECT date_trunc('day', timestamp {trading_day_bucket_sql()}) AS trading_day ..."
    """
    return "AT TIME ZONE 'Asia/Kolkata'"

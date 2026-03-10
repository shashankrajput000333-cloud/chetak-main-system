"""NSE market calendar — holidays, trading hours, trading day checks.

Uses ``exchange_calendars`` XNSE calendar (community-maintained, 20+ years).
Falls back to hardcoded 2026 holidays if exchange_calendars is not installed.

IST is fixed UTC+5:30 — India has NO daylight saving time.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

log = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

# Lazy-loaded XNSE calendar singleton
_xnse_calendar = None


def _get_xnse():
    """Lazy-load NSE/BSE calendar (avoids import-time cost).

    Tries XNSE first, then XBOM (BSE shares same holidays).
    Returns None if exchange_calendars is unavailable or calendar not found.
    """
    global _xnse_calendar  # noqa: PLW0603
    if _xnse_calendar is None:
        try:
            import exchange_calendars as xcals
            for name in ("XNSE", "XBOM"):
                try:
                    _xnse_calendar = xcals.get_calendar(name)
                    log.info("Loaded exchange calendar %s", name)
                    break
                except Exception:
                    continue
            if _xnse_calendar is None:
                log.warning("No XNSE/XBOM calendar found, using hardcoded holidays")
        except ImportError:
            log.warning("exchange_calendars not installed, using hardcoded holidays")
    return _xnse_calendar


# Hardcoded fallback for when exchange_calendars is not available
_HOLIDAYS_2026_FALLBACK: frozenset[date] = frozenset({
    date(2026, 1, 26),   # Republic Day
    date(2026, 3, 3),    # Holi
    date(2026, 3, 26),   # Shri Ram Navami
    date(2026, 3, 31),   # Shri Mahavir Jayanti
    date(2026, 4, 3),    # Good Friday
    date(2026, 4, 14),   # Dr. Ambedkar Jayanti
    date(2026, 5, 1),    # Maharashtra Day
    date(2026, 5, 28),   # Bakri Id
    date(2026, 6, 26),   # Muharram
    date(2026, 9, 14),   # Ganesh Chaturthi
    date(2026, 10, 2),   # Mahatma Gandhi Jayanti
    date(2026, 10, 20),  # Dussehra
    date(2026, 11, 10),  # Diwali Balipratipada
    date(2026, 11, 24),  # Guru Nanak Jayanti
})


def is_trading_day(dt: date) -> bool:
    """True if dt is an NSE trading session (not weekend, not holiday)."""
    if dt.weekday() >= 5:
        return False
    xnse = _get_xnse()
    if xnse is not None:
        import pandas as pd
        try:
            return xnse.is_session(pd.Timestamp(dt))
        except Exception:
            pass
    # Fallback: check hardcoded holidays
    return dt not in _HOLIDAYS_2026_FALLBACK


def trading_days_between(start: date, end: date) -> list[date]:
    """Return list of NSE trading days in [start, end] range."""
    xnse = _get_xnse()
    if xnse is not None:
        import pandas as pd
        try:
            sessions = xnse.sessions_in_range(pd.Timestamp(start), pd.Timestamp(end))
            return [s.date() for s in sessions]
        except Exception:
            pass
    # Fallback: weekdays minus hardcoded holidays
    days = []
    current = start
    while current <= end:
        if current.weekday() < 5 and current not in _HOLIDAYS_2026_FALLBACK:
            days.append(current)
        current += timedelta(days=1)
    return days


def is_market_window(now: datetime | None = None) -> bool:
    """True if within NSE extended session (09:00-16:00 IST, weekday, non-holiday)."""
    if now is None:
        now = datetime.now(IST)
    if now.weekday() >= 5:
        return False
    if not is_trading_day(now.date()):
        return False
    return 9 <= now.hour < 16


# Backward compatibility: computed from exchange_calendars if available
def _compute_nse_holidays_2026() -> frozenset[date]:
    """Compute 2026 NSE holidays from exchange_calendars or use fallback."""
    xnse = _get_xnse()
    if xnse is not None:
        import pandas as pd
        try:
            year_start = pd.Timestamp("2026-01-01")
            year_end = pd.Timestamp("2026-12-31")
            sessions = set(s.date() for s in xnse.sessions_in_range(year_start, year_end))
            holidays = set()
            current = date(2026, 1, 1)
            end = date(2026, 12, 31)
            while current <= end:
                if current.weekday() < 5 and current not in sessions:
                    holidays.add(current)
                current += timedelta(days=1)
            return frozenset(holidays)
        except Exception:
            pass
    return _HOLIDAYS_2026_FALLBACK


NSE_HOLIDAYS_2026: frozenset[date] = _compute_nse_holidays_2026()

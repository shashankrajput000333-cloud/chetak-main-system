"""NSE market holidays and trading-hours guard.

Updated annually from NSE circular (published each December).
IST is fixed UTC+5:30 — India has NO daylight saving time.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# NSE holidays 2026 — verified against NSE circular (nseindia.com, cleartax.in, profitmart.in)
# Only weekday closures listed. Weekend holidays (Mahashivratri Sun, Id-Ul-Fitr Sat,
# Independence Day Sat, Diwali Laxmi Pujan Sun, Christmas Fri→no closure) excluded.
NSE_HOLIDAYS_2026: frozenset[date] = frozenset({
    date(2026, 1, 26),   # Republic Day (Monday)
    date(2026, 3, 3),    # Holi (Tuesday)
    date(2026, 3, 26),   # Shri Ram Navami (Thursday)
    date(2026, 3, 31),   # Shri Mahavir Jayanti (Tuesday)
    date(2026, 4, 3),    # Good Friday (Friday)
    date(2026, 4, 14),   # Dr. Ambedkar Jayanti (Tuesday)
    date(2026, 5, 1),    # Maharashtra Day (Friday)
    date(2026, 5, 28),   # Bakri Id (Thursday)
    date(2026, 6, 26),   # Muharram (Friday)
    date(2026, 9, 14),   # Ganesh Chaturthi (Monday)
    date(2026, 10, 2),   # Mahatma Gandhi Jayanti (Friday)
    date(2026, 10, 20),  # Dussehra (Tuesday)
    date(2026, 11, 10),  # Diwali Balipratipada (Tuesday)
    date(2026, 11, 24),  # Guru Nanak Jayanti (Tuesday)
})


def is_market_window(now: datetime | None = None) -> bool:
    """True if within NSE extended session (09:00-16:00 IST, weekday, non-holiday)."""
    if now is None:
        now = datetime.now(IST)
    if now.weekday() >= 5:
        return False
    if now.date() in NSE_HOLIDAYS_2026:
        return False
    return 9 <= now.hour < 16

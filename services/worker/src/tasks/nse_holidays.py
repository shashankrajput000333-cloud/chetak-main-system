"""NSE market holidays and trading-hours guard.

Updated annually from NSE circular (published each December).
IST is fixed UTC+5:30 — India has NO daylight saving time.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# NSE holidays 2026 — update from circular in Dec 2025
NSE_HOLIDAYS_2026: frozenset[date] = frozenset({
    date(2026, 1, 26),   # Republic Day
    date(2026, 2, 17),   # Mahashivratri
    date(2026, 3, 10),   # Holi
    date(2026, 3, 30),   # Id-ul-Fitr
    date(2026, 4, 2),    # Ram Navami
    date(2026, 4, 3),    # Good Friday
    date(2026, 4, 14),   # Dr. Ambedkar Jayanti
    date(2026, 5, 1),    # Maharashtra Day
    date(2026, 6, 5),    # Id-ul-Zuha
    date(2026, 7, 6),    # Muharram
    date(2026, 8, 15),   # Independence Day
    date(2026, 9, 4),    # Milad-un-Nabi
    date(2026, 10, 2),   # Mahatma Gandhi Jayanti
    date(2026, 10, 20),  # Dussehra
    date(2026, 11, 9),   # Diwali (Laxmi Pujan)
    date(2026, 11, 10),  # Diwali (Balipratipada)
    date(2026, 11, 30),  # Guru Nanak Jayanti
    date(2026, 12, 25),  # Christmas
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

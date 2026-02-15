"""Indian market calendar -- NSE holidays and trading hours.

Zero external dependencies. Fits chetak-models pattern.

Usage::

    cal = IndianMarketCalendar()
    cal.is_trading_day(date(2025, 1, 26))   # False (Republic Day)
    cal.is_market_hours(datetime.now(IST))   # True/False
    cal.next_trading_day(date(2025, 8, 15))  # next non-holiday weekday
"""
from __future__ import annotations

import datetime
from typing import Final

__all__ = [
    "IndianMarketCalendar",
    "IST",
    "MARKET_OPEN",
    "MARKET_CLOSE",
    "PRE_MARKET_OPEN",
]

IST: Final = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

MARKET_OPEN: Final = datetime.time(9, 15, tzinfo=IST)
MARKET_CLOSE: Final = datetime.time(15, 30, tzinfo=IST)
PRE_MARKET_OPEN: Final = datetime.time(9, 0, tzinfo=IST)

# NSE holidays (non-weekend market closures) for 2024-2026.
# Source: NSE circular -- updated annually.
_NSE_HOLIDAYS: frozenset[datetime.date] = frozenset({
    # ── 2024 ──────────────────────────────────────────
    datetime.date(2024, 1, 26),   # Republic Day
    datetime.date(2024, 3, 8),    # Maha Shivaratri
    datetime.date(2024, 3, 25),   # Holi
    datetime.date(2024, 3, 29),   # Good Friday
    datetime.date(2024, 4, 11),   # Id-Ul-Fitr (Ramadan)
    datetime.date(2024, 4, 14),   # Dr. Ambedkar Jayanti
    datetime.date(2024, 4, 17),   # Ram Navami
    datetime.date(2024, 4, 21),   # Mahavir Jayanti
    datetime.date(2024, 5, 1),    # Maharashtra Day
    datetime.date(2024, 5, 23),   # Buddha Purnima
    datetime.date(2024, 6, 17),   # Eid-Ul-Adha (Bakri Id)
    datetime.date(2024, 7, 17),   # Muharram
    datetime.date(2024, 8, 15),   # Independence Day
    datetime.date(2024, 9, 16),   # Milad-Un-Nabi
    datetime.date(2024, 10, 2),   # Mahatma Gandhi Jayanti
    datetime.date(2024, 10, 12),  # Dussehra
    datetime.date(2024, 11, 1),   # Diwali (Laxmi Pujan)
    datetime.date(2024, 11, 15),  # Gurunanak Jayanti
    datetime.date(2024, 12, 25),  # Christmas
    # ── 2025 ──────────────────────────────────────────
    datetime.date(2025, 1, 26),   # Republic Day
    datetime.date(2025, 2, 26),   # Maha Shivaratri
    datetime.date(2025, 3, 14),   # Holi
    datetime.date(2025, 3, 31),   # Id-Ul-Fitr (Ramadan)
    datetime.date(2025, 4, 10),   # Mahavir Jayanti
    datetime.date(2025, 4, 14),   # Dr. Ambedkar Jayanti
    datetime.date(2025, 4, 18),   # Good Friday
    datetime.date(2025, 5, 1),    # Maharashtra Day
    datetime.date(2025, 5, 12),   # Buddha Purnima
    datetime.date(2025, 6, 7),    # Eid-Ul-Adha (Bakri Id)
    datetime.date(2025, 7, 6),    # Muharram
    datetime.date(2025, 8, 15),   # Independence Day
    datetime.date(2025, 8, 16),   # Parsi New Year
    datetime.date(2025, 9, 5),    # Milad-Un-Nabi
    datetime.date(2025, 10, 2),   # Mahatma Gandhi Jayanti / Dussehra
    datetime.date(2025, 10, 21),  # Diwali (Laxmi Pujan)
    datetime.date(2025, 10, 22),  # Diwali Balipratipada
    datetime.date(2025, 11, 5),   # Gurunanak Jayanti
    datetime.date(2025, 12, 25),  # Christmas
    # ── 2026 ──────────────────────────────────────────
    datetime.date(2026, 1, 26),   # Republic Day
    datetime.date(2026, 2, 17),   # Maha Shivaratri
    datetime.date(2026, 3, 4),    # Holi
    datetime.date(2026, 3, 20),   # Id-Ul-Fitr (Ramadan)
    datetime.date(2026, 3, 30),   # Ram Navami
    datetime.date(2026, 4, 3),    # Good Friday
    datetime.date(2026, 4, 14),   # Dr. Ambedkar Jayanti
    datetime.date(2026, 5, 1),    # Maharashtra Day / Buddha Purnima
    datetime.date(2026, 5, 27),   # Eid-Ul-Adha (Bakri Id)
    datetime.date(2026, 6, 25),   # Muharram
    datetime.date(2026, 8, 15),   # Independence Day
    datetime.date(2026, 8, 25),   # Milad-Un-Nabi
    datetime.date(2026, 10, 2),   # Mahatma Gandhi Jayanti
    datetime.date(2026, 10, 20),  # Dussehra
    datetime.date(2026, 11, 9),   # Diwali (Laxmi Pujan)
    datetime.date(2026, 11, 24),  # Gurunanak Jayanti
    datetime.date(2026, 12, 25),  # Christmas
})


class IndianMarketCalendar:
    """NSE market calendar with holiday and trading-hours awareness."""

    def __init__(self, extra_holidays: frozenset[datetime.date] | None = None) -> None:
        self._holidays = _NSE_HOLIDAYS | (extra_holidays or frozenset())

    @property
    def holidays(self) -> frozenset[datetime.date]:
        return self._holidays

    def is_trading_day(self, d: datetime.date) -> bool:
        """True if *d* is a weekday and not an NSE holiday."""
        return d.weekday() < 5 and d not in self._holidays

    def next_trading_day(self, d: datetime.date) -> datetime.date:
        """Return the next trading day strictly after *d*."""
        candidate = d + datetime.timedelta(days=1)
        while not self.is_trading_day(candidate):
            candidate += datetime.timedelta(days=1)
        return candidate

    def prev_trading_day(self, d: datetime.date) -> datetime.date:
        """Return the previous trading day strictly before *d*."""
        candidate = d - datetime.timedelta(days=1)
        while not self.is_trading_day(candidate):
            candidate -= datetime.timedelta(days=1)
        return candidate

    @staticmethod
    def market_open_time() -> datetime.time:
        return MARKET_OPEN

    @staticmethod
    def market_close_time() -> datetime.time:
        return MARKET_CLOSE

    @staticmethod
    def pre_market_open() -> datetime.time:
        return PRE_MARKET_OPEN

    def is_market_hours(self, dt: datetime.datetime) -> bool:
        """True if *dt* falls within NSE trading hours on a trading day."""
        ist_dt = dt.astimezone(IST)
        if not self.is_trading_day(ist_dt.date()):
            return False
        t = ist_dt.timetz()
        return MARKET_OPEN <= t <= MARKET_CLOSE

    def is_expiry_day(self, d: datetime.date) -> bool:
        """True if *d* is a weekly expiry (Thursday) or monthly expiry (last Thursday).

        If Thursday is a holiday, expiry shifts to Wednesday.
        """
        if d.weekday() == 3 and self.is_trading_day(d):
            return True
        # If Thursday is a holiday, Wednesday becomes expiry
        if d.weekday() == 2:
            thursday = d + datetime.timedelta(days=1)
            return not self.is_trading_day(thursday) and thursday.weekday() == 3
        return False

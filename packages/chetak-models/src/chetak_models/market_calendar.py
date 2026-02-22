"""Market calendars -- trading hours, holidays, and timezone awareness.

Provides pluggable market calendars for global exchanges:
- ``IndianMarketCalendar`` (NSE/BSE)
- ``USMarketCalendar`` (NYSE/NASDAQ)
- ``CryptoCalendar`` (24/7/365)

Usage::

    cal = IndianMarketCalendar()
    cal.is_trading_day(date(2025, 1, 26))   # False (Republic Day)
    cal.is_market_hours(datetime.now(IST))   # True/False
    cal.next_trading_day(date(2025, 8, 15))  # next non-holiday weekday
"""
from __future__ import annotations

import datetime
from abc import ABC, abstractmethod
from typing import Final

__all__ = [
    "MarketCalendar",
    "IndianMarketCalendar",
    "USMarketCalendar",
    "CryptoCalendar",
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


# ── Abstract Base ──────────────────────────────────────────────────────────

class MarketCalendar(ABC):
    """Abstract base for pluggable market calendars.

    Subclass this to support different exchanges (NSE, NYSE, Crypto, etc.).
    The DailyOrchestrator and strategy engine use this interface to determine
    trading hours, holidays, and session boundaries.
    """

    @abstractmethod
    def is_trading_day(self, d: datetime.date) -> bool:
        """True if *d* is a valid trading day."""
        ...

    @abstractmethod
    def is_market_hours(self, dt: datetime.datetime) -> bool:
        """True if *dt* falls within trading hours on a trading day."""
        ...

    @abstractmethod
    def get_timezone(self) -> datetime.timezone:
        """Return the exchange's primary timezone."""
        ...

    @abstractmethod
    def get_session_end(self, dt: datetime.datetime) -> datetime.datetime:
        """Return the session end time for the trading day containing *dt*."""
        ...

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


class IndianMarketCalendar(MarketCalendar):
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

    def get_timezone(self) -> datetime.timezone:
        return IST

    def get_session_end(self, dt: datetime.datetime) -> datetime.datetime:
        ist_dt = dt.astimezone(IST)
        return datetime.datetime.combine(ist_dt.date(), MARKET_CLOSE)


# ── US Market Calendar ─────────────────────────────────────────────────────

_US_EASTERN = datetime.timezone(datetime.timedelta(hours=-5))
_NYSE_OPEN: Final = datetime.time(9, 30, tzinfo=_US_EASTERN)
_NYSE_CLOSE: Final = datetime.time(16, 0, tzinfo=_US_EASTERN)

# Major US market holidays (simplified — MLK, Presidents, Memorial, 
# Independence, Labor, Thanksgiving, Christmas, New Year, Good Friday)
_US_HOLIDAYS_2025_2026: frozenset[datetime.date] = frozenset({
    # 2025
    datetime.date(2025, 1, 1),    # New Year
    datetime.date(2025, 1, 20),   # MLK Day
    datetime.date(2025, 2, 17),   # Presidents Day
    datetime.date(2025, 4, 18),   # Good Friday
    datetime.date(2025, 5, 26),   # Memorial Day
    datetime.date(2025, 6, 19),   # Juneteenth
    datetime.date(2025, 7, 4),    # Independence Day
    datetime.date(2025, 9, 1),    # Labor Day
    datetime.date(2025, 11, 27),  # Thanksgiving
    datetime.date(2025, 12, 25),  # Christmas
    # 2026
    datetime.date(2026, 1, 1),    # New Year
    datetime.date(2026, 1, 19),   # MLK Day
    datetime.date(2026, 2, 16),   # Presidents Day
    datetime.date(2026, 4, 3),    # Good Friday
    datetime.date(2026, 5, 25),   # Memorial Day
    datetime.date(2026, 6, 19),   # Juneteenth
    datetime.date(2026, 7, 3),    # Independence Day (observed)
    datetime.date(2026, 9, 7),    # Labor Day
    datetime.date(2026, 11, 26),  # Thanksgiving
    datetime.date(2026, 12, 25),  # Christmas
})


class USMarketCalendar(MarketCalendar):
    """NYSE/NASDAQ market calendar."""

    def __init__(self, extra_holidays: frozenset[datetime.date] | None = None) -> None:
        self._holidays = _US_HOLIDAYS_2025_2026 | (extra_holidays or frozenset())

    def is_trading_day(self, d: datetime.date) -> bool:
        return d.weekday() < 5 and d not in self._holidays

    def is_market_hours(self, dt: datetime.datetime) -> bool:
        et_dt = dt.astimezone(_US_EASTERN)
        if not self.is_trading_day(et_dt.date()):
            return False
        t = et_dt.timetz()
        return _NYSE_OPEN <= t <= _NYSE_CLOSE

    def get_timezone(self) -> datetime.timezone:
        return _US_EASTERN

    def get_session_end(self, dt: datetime.datetime) -> datetime.datetime:
        et_dt = dt.astimezone(_US_EASTERN)
        return datetime.datetime.combine(et_dt.date(), _NYSE_CLOSE)

    @staticmethod
    def market_open_time() -> datetime.time:
        return _NYSE_OPEN

    @staticmethod
    def market_close_time() -> datetime.time:
        return _NYSE_CLOSE


# ── Crypto Calendar ────────────────────────────────────────────────────────

class CryptoCalendar(MarketCalendar):
    """Crypto market calendar — 24/7/365, no holidays."""

    def is_trading_day(self, d: datetime.date) -> bool:
        return True  # Crypto never sleeps

    def is_market_hours(self, dt: datetime.datetime) -> bool:
        return True  # 24/7

    def get_timezone(self) -> datetime.timezone:
        return datetime.timezone.utc

    def get_session_end(self, dt: datetime.datetime) -> datetime.datetime:
        # No session end — use midnight UTC as a logical boundary
        utc_dt = dt.astimezone(datetime.timezone.utc)
        return datetime.datetime.combine(
            utc_dt.date() + datetime.timedelta(days=1),
            datetime.time(0, 0, tzinfo=datetime.timezone.utc),
        )

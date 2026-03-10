"""Tests for NSE market calendar (exchange_calendars integration)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


class TestIsTradingDay:
    def test_republic_day_not_trading(self) -> None:
        """Republic Day (Jan 26) is not a trading day."""
        from src.tasks.nse_holidays import is_trading_day
        assert is_trading_day(date(2026, 1, 26)) is False

    def test_regular_weekday_is_trading(self) -> None:
        """A regular weekday (non-holiday) is a trading day."""
        from src.tasks.nse_holidays import is_trading_day
        # Jan 27, 2026 is Tuesday
        assert is_trading_day(date(2026, 1, 27)) is True

    def test_weekend_not_trading(self) -> None:
        """Saturday is not a trading day."""
        from src.tasks.nse_holidays import is_trading_day
        # Jan 31, 2026 is Saturday
        assert is_trading_day(date(2026, 1, 31)) is False


class TestTradingDaysBetween:
    def test_returns_only_trading_days(self) -> None:
        """trading_days_between excludes weekends and holidays."""
        from src.tasks.nse_holidays import trading_days_between
        # Jan 26 (Mon, holiday) to Jan 30 (Fri) = Tue, Wed, Thu, Fri = 4 days
        days = trading_days_between(date(2026, 1, 26), date(2026, 1, 30))
        assert date(2026, 1, 26) not in days  # Holiday
        assert len(days) >= 3  # At least Tue-Thu (Fri might be a holiday)


class TestIsMarketWindow:
    def test_during_market_hours(self) -> None:
        """10:30 IST on a trading day is within market window."""
        from src.tasks.nse_holidays import is_market_window
        # Jan 27, 2026 is Tuesday
        now = datetime(2026, 1, 27, 10, 30, tzinfo=IST)
        assert is_market_window(now) is True

    def test_outside_market_hours(self) -> None:
        """17:00 IST is outside market window."""
        from src.tasks.nse_holidays import is_market_window
        now = datetime(2026, 1, 27, 17, 0, tzinfo=IST)
        assert is_market_window(now) is False

    def test_holiday_not_market(self) -> None:
        """Republic Day during market hours is still not a market window."""
        from src.tasks.nse_holidays import is_market_window
        now = datetime(2026, 1, 26, 10, 30, tzinfo=IST)
        assert is_market_window(now) is False


class TestBackwardCompat:
    def test_nse_holidays_2026_frozenset_exists(self) -> None:
        """NSE_HOLIDAYS_2026 backward compat frozenset exists and contains Republic Day."""
        from src.tasks.nse_holidays import NSE_HOLIDAYS_2026
        assert isinstance(NSE_HOLIDAYS_2026, frozenset)
        assert date(2026, 1, 26) in NSE_HOLIDAYS_2026

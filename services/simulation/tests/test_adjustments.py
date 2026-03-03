"""Tests for corporate action price adjustments."""
from __future__ import annotations

from src.backtesting.adjustments import CorporateAction, adjust_prices


class TestSplitAdjustment:
    """1:2 split halves pre-split prices and doubles volume."""

    def test_split_adjusts_pre_split_candles(self) -> None:
        candles = [
            {
                "symbol": "NSE:RELIANCE-EQ",
                "timestamp": 1704067200000,  # 2024-01-01
                "open": 2500.0,
                "high": 2520.0,
                "low": 2490.0,
                "close": 2510.0,
                "volume": 100000,
            },
            {
                "symbol": "NSE:RELIANCE-EQ",
                "timestamp": 1704153600000,  # 2024-01-02
                "open": 2520.0,
                "high": 2540.0,
                "low": 2500.0,
                "close": 2530.0,
                "volume": 120000,
            },
            {
                "symbol": "NSE:RELIANCE-EQ",
                "timestamp": 1704240000000,  # 2024-01-03 (split date)
                "open": 1260.0,
                "high": 1275.0,
                "low": 1250.0,
                "close": 1270.0,
                "volume": 250000,
            },
        ]

        action = CorporateAction(
            action_type="split",
            date="2024-01-03",
            ratio=2.0,
            amount=0.0,
        )

        result = adjust_prices(candles, [action])

        # Pre-split candles: OHLC divided by 2, volume multiplied by 2
        assert result[0]["open"] == 1250.0
        assert result[0]["high"] == 1260.0
        assert result[0]["low"] == 1245.0
        assert result[0]["close"] == 1255.0
        assert result[0]["volume"] == 200000

        assert result[1]["open"] == 1260.0
        assert result[1]["high"] == 1270.0
        assert result[1]["low"] == 1250.0
        assert result[1]["close"] == 1265.0
        assert result[1]["volume"] == 240000

        # Post-split candle (on or after split date): unchanged
        assert result[2]["open"] == 1260.0
        assert result[2]["high"] == 1275.0
        assert result[2]["low"] == 1250.0
        assert result[2]["close"] == 1270.0
        assert result[2]["volume"] == 250000


class TestBonusAdjustment:
    """1:1 bonus halves pre-bonus prices and doubles volume."""

    def test_bonus_adjusts_pre_bonus_candles(self) -> None:
        candles = [
            {
                "symbol": "NSE:TCS-EQ",
                "timestamp": 1704067200000,  # 2024-01-01
                "open": 4000.0,
                "high": 4050.0,
                "low": 3980.0,
                "close": 4020.0,
                "volume": 50000,
            },
            {
                "symbol": "NSE:TCS-EQ",
                "timestamp": 1704153600000,  # 2024-01-02 (bonus date)
                "open": 2010.0,
                "high": 2030.0,
                "low": 2000.0,
                "close": 2020.0,
                "volume": 100000,
            },
        ]

        action = CorporateAction(
            action_type="bonus",
            date="2024-01-02",
            ratio=1.0,  # 1:1 bonus
            amount=0.0,
        )

        result = adjust_prices(candles, [action])

        # Pre-bonus: OHLC / (1 + 1.0) = / 2, volume * (1 + 1.0) = * 2
        assert result[0]["open"] == 2000.0
        assert result[0]["high"] == 2025.0
        assert result[0]["low"] == 1990.0
        assert result[0]["close"] == 2010.0
        assert result[0]["volume"] == 100000

        # On/after bonus date: unchanged
        assert result[1]["open"] == 2010.0
        assert result[1]["high"] == 2030.0
        assert result[1]["low"] == 2000.0
        assert result[1]["close"] == 2020.0
        assert result[1]["volume"] == 100000


class TestDividendAdjustment:
    """Dividend subtracts amount from pre-ex-date OHLC prices."""

    def test_dividend_adjusts_pre_exdate_candles(self) -> None:
        candles = [
            {
                "symbol": "NSE:INFY-EQ",
                "timestamp": 1704067200000,  # 2024-01-01
                "open": 1500.0,
                "high": 1520.0,
                "low": 1490.0,
                "close": 1510.0,
                "volume": 200000,
            },
            {
                "symbol": "NSE:INFY-EQ",
                "timestamp": 1704153600000,  # 2024-01-02 (ex-dividend date)
                "open": 1490.0,
                "high": 1505.0,
                "low": 1480.0,
                "close": 1500.0,
                "volume": 180000,
            },
        ]

        action = CorporateAction(
            action_type="dividend",
            date="2024-01-02",
            ratio=0.0,
            amount=10.0,  # ₹10 per share
        )

        result = adjust_prices(candles, [action])

        # Pre-ex-date: OHLC - 10.0, volume unchanged
        assert result[0]["open"] == 1490.0
        assert result[0]["high"] == 1510.0
        assert result[0]["low"] == 1480.0
        assert result[0]["close"] == 1500.0
        assert result[0]["volume"] == 200000

        # On/after ex-date: unchanged
        assert result[1]["open"] == 1490.0
        assert result[1]["high"] == 1505.0
        assert result[1]["low"] == 1480.0
        assert result[1]["close"] == 1500.0
        assert result[1]["volume"] == 180000

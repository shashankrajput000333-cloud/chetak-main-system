"""Tests for daily performance narrative task."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_async_cm(return_value):
    """Create an object supporting ``async with`` that yields *return_value*."""
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=return_value)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


@pytest.fixture
def mock_pool():
    """Create a mock asyncpg pool with realistic query results."""
    conn = AsyncMock()

    # Day P&L
    conn.fetchrow.side_effect = [
        # pnl_row
        {"day_pnl": 12450.0, "trade_count": 47, "buy_count": 24, "sell_count": 23},
        # prev_row
        {"prev_pnl": 8200.0},
        # mtd_row
        {"mtd_pnl": 48200.0},
        # margin_row
        {"utilization_pct": 42.0, "total_used": 840000.0, "total_available": 2000000.0},
        # otr_row
        {"order_count": 150},
    ]

    # Strategy breakdown
    conn.fetch.side_effect = [
        # strat_rows
        [
            {"strategy_name": "EMA Crossover", "trades": 23, "pnl": 8200.0, "wins": 10, "sell_trades": 15},
            {"strategy_name": "RSI Mean Reversion", "trades": 24, "pnl": 4250.0, "wins": 8, "sell_trades": 14},
        ],
        # symbol_rows
        [
            {"symbol": "RELIANCE", "pnl": 3400.0},
            {"symbol": "TCS", "pnl": 1200.0},
            {"symbol": "INFY", "pnl": -1200.0},
        ],
        # open_pos
        [
            {"symbol": "HDFC", "current_qty": 50, "avg_price": 1540.25},
            {"symbol": "TCS", "current_qty": 25, "avg_price": 3820.50},
        ],
    ]

    # breach_count
    conn.fetchval.return_value = 0

    pool = MagicMock()
    pool.acquire.return_value = _make_async_cm(conn)
    pool.close = AsyncMock()
    return pool


def test_send_daily_narrative(mock_pool):
    """Test daily narrative generates and dispatches correctly."""
    with patch("src.tasks.daily_narrative.send_telegram") as mock_tg, \
         patch("src.tasks.daily_narrative.create_worker_pool",
               new_callable=AsyncMock, return_value=mock_pool):
        mock_tg.delay = MagicMock()

        from src.tasks.daily_narrative import send_daily_narrative

        result = send_daily_narrative()

        assert result["status"] == "sent"
        mock_tg.delay.assert_called_once()
        msg = mock_tg.delay.call_args[0][0]
        assert "DAILY PERFORMANCE REPORT" in msg
        assert "12,450" in msg
        assert "EMA Crossover" in msg
        assert "RELIANCE" in msg


def test_zero_trades_day():
    """Test narrative handles a day with zero trades gracefully."""
    conn = AsyncMock()
    conn.fetchrow.side_effect = [
        {"day_pnl": 0.0, "trade_count": 0, "buy_count": 0, "sell_count": 0},
        {"prev_pnl": 5000.0},
        {"mtd_pnl": 5000.0},
        None,  # no margin snapshot
        {"order_count": 0},
    ]
    conn.fetch.side_effect = [[], [], []]
    conn.fetchval.return_value = 0

    pool = MagicMock()
    pool.acquire.return_value = _make_async_cm(conn)
    pool.close = AsyncMock()

    with patch("src.tasks.daily_narrative.send_telegram") as mock_tg, \
         patch("src.tasks.daily_narrative.create_worker_pool",
               new_callable=AsyncMock, return_value=pool):
        mock_tg.delay = MagicMock()

        from src.tasks.daily_narrative import send_daily_narrative

        result = send_daily_narrative()

        assert result["status"] == "sent"
        msg = mock_tg.delay.call_args[0][0]
        assert "Trades:</b> 0" in msg
        assert "Open positions:</b> 0" in msg


def test_narrative_db_failure():
    """Test narrative handles DB failures gracefully."""
    with patch("src.tasks.daily_narrative.create_worker_pool",
               new_callable=AsyncMock, side_effect=ConnectionError("DB unreachable")):

        from src.tasks.daily_narrative import send_daily_narrative

        result = send_daily_narrative()

        assert result["status"] == "failed"

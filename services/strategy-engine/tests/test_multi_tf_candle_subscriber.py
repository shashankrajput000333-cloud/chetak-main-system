"""Tests for multi-TF candle subscriber (DB polling).

QCLAW: Q-Adapter layer test (DB access).
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.data.multi_tf_candle_subscriber import MultiTFCandleSubscriber
from src.ml.live_multi_tf_computer import LiveMultiTFComputer


def _make_mock_pool(rows_per_query: int = 10):
    """Create a mock asyncpg pool that returns synthetic rows."""
    mock_conn = AsyncMock()
    rows = [
        {
            "timestamp": i,
            "open": 100.0,
            "high": 101.0,
            "low": 99.0,
            "close": 100.5,
            "volume": 5000,
        }
        for i in range(rows_per_query)
    ]
    mock_conn.fetch.return_value = [MagicMock(**r) for r in rows]

    mock_pool = MagicMock()
    mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)

    return mock_pool, mock_conn


@pytest.mark.asyncio()
async def test_poll_queries_all_timeframes() -> None:
    """Polling should query 5m, 15m, 1h, daily for each symbol."""
    pool, conn = _make_mock_pool()
    computer = LiveMultiTFComputer()
    subscriber = MultiTFCandleSubscriber(
        pool=pool, computer=computer,
        symbols=["NSE:RELIANCE"],
    )

    await subscriber._poll_all()

    # 4 timeframes x 1 symbol = 4 queries
    assert conn.fetch.call_count == 4


@pytest.mark.asyncio()
async def test_poll_updates_computer_buffers() -> None:
    """After polling, the computer should have buffered candles."""
    pool, conn = _make_mock_pool(rows_per_query=25)
    computer = LiveMultiTFComputer()
    subscriber = MultiTFCandleSubscriber(
        pool=pool, computer=computer,
        symbols=["NSE:RELIANCE"],
    )

    await subscriber._poll_all()

    # Computer should now have data for at least the 5m timeframe
    # (25 rows returned, min_candles for 5m is 20)
    features = computer.get_features("NSE:RELIANCE")
    assert features is not None


def test_update_symbols() -> None:
    """Symbol list should be updateable at runtime."""
    subscriber = MultiTFCandleSubscriber(
        pool=None, computer=LiveMultiTFComputer(),
        symbols=["SYM_A"],
    )
    assert subscriber._symbols == ["SYM_A"]

    subscriber.update_symbols(["SYM_B", "SYM_C"])
    assert subscriber._symbols == ["SYM_B", "SYM_C"]


def test_stop_flag() -> None:
    """stop() should set running to False."""
    subscriber = MultiTFCandleSubscriber(
        pool=None, computer=LiveMultiTFComputer(),
        symbols=[],
    )
    subscriber._running = True
    subscriber.stop()
    assert subscriber._running is False


@pytest.mark.asyncio()
async def test_poll_handles_no_pool() -> None:
    """With pool=None, polling should silently return."""
    computer = LiveMultiTFComputer()
    subscriber = MultiTFCandleSubscriber(
        pool=None, computer=computer,
        symbols=["NSE:RELIANCE"],
    )

    # Should not raise
    await subscriber._poll_all()
    assert computer.get_features("NSE:RELIANCE") is None

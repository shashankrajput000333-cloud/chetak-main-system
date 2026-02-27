"""Tests for TickServicer -- broadcast_tick subscriber safety."""
from __future__ import annotations

import asyncio

import pytest

from src.grpc.grpc_service import TickServicer
from src.models import NormalizedTick


def _make_tick(symbol: str = "NSE:RELIANCE-EQ") -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        price=2450.0,
        volume=1000,
        timestamp=1_700_000_000_000,
        bid=2449.0,
        ask=2451.0,
        broker="test",
    )


class TestBroadcastTickSafety:
    """C-01: broadcast_tick must snapshot subscribers under lock."""

    @pytest.mark.asyncio
    async def test_broadcast_with_no_subscribers_short_circuits(self):
        """broadcast_tick returns immediately when no subscribers exist."""
        servicer = TickServicer()
        # Should not raise — no subscribers for this symbol
        await servicer.broadcast_tick(_make_tick())

    @pytest.mark.asyncio
    async def test_concurrent_unsubscribe_during_broadcast(self):
        """Removing a subscriber while broadcast iterates must not crash."""
        servicer = TickServicer()
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        symbol = "NSE:RELIANCE-EQ"

        # Register subscriber
        async with servicer._lock:
            servicer._subscribers[symbol].append(queue)

        # Simulate concurrent: broadcast in one task, unsubscribe in another
        async def unsubscribe_soon():
            await asyncio.sleep(0)  # yield control
            async with servicer._lock:
                subs = servicer._subscribers.get(symbol, [])
                if queue in subs:
                    subs.remove(queue)

        # Run both concurrently -- must NOT raise RuntimeError
        await asyncio.gather(
            servicer.broadcast_tick(_make_tick(symbol)),
            unsubscribe_soon(),
        )

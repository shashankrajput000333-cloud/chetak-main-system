"""Tests for fill_processing supervisor — restart limiting (C-07)."""
from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.fill_processing import FillProcessingService


def _make_service() -> FillProcessingService:
    """Create a FillProcessingService with mock dependencies."""
    return FillProcessingService(
        strategies={},
        position_managers={},
        performance_tracker=MagicMock(),
        trade_journal=MagicMock(),
        redis_manager=MagicMock(),
        redis_session_db=2,
    )


class TestFillSupervisor:
    """C-07: Verify fill supervisor stops after MAX_RESTARTS."""

    async def test_supervisor_stops_after_max_restarts(self):
        """Fill supervisor must stop after MAX_RESTARTS consecutive crashes."""
        fp = _make_service()
        fp.set_order_publisher(AsyncMock())
        shutdown = asyncio.Event()

        crash_count = 0

        async def crashing_loop(evt):
            nonlocal crash_count
            crash_count += 1
            raise RuntimeError("simulated crash")

        with patch.object(fp, "_fill_loop", side_effect=crashing_loop):
            await fp.run(shutdown)

        assert crash_count == fp.MAX_RESTARTS

    async def test_clean_exit_does_not_count_as_crash(self):
        """A clean shutdown (no exception) should not restart."""
        fp = _make_service()
        fp.set_order_publisher(AsyncMock())
        shutdown = asyncio.Event()

        call_count = 0

        async def clean_loop(evt):
            nonlocal call_count
            call_count += 1
            # Clean exit — no exception

        with patch.object(fp, "_fill_loop", side_effect=clean_loop):
            await fp.run(shutdown)

        assert call_count == 1

    async def test_cancellation_breaks_supervisor(self):
        """CancelledError should exit supervisor immediately."""
        fp = _make_service()
        fp.set_order_publisher(AsyncMock())
        shutdown = asyncio.Event()

        async def cancel_loop(evt):
            raise asyncio.CancelledError()

        with patch.object(fp, "_fill_loop", side_effect=cancel_loop):
            await fp.run(shutdown)

        # Should exit without hitting MAX_RESTARTS

    async def test_max_restarts_constant_exists(self):
        """Verify MAX_RESTARTS class constant is defined."""
        assert hasattr(FillProcessingService, "MAX_RESTARTS")
        assert FillProcessingService.MAX_RESTARTS >= 3

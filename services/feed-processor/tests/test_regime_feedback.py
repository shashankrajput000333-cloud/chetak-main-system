"""Tests for regime multiplier feedback loop."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_set_regime_multiplier():
    """set_regime_multiplier() updates the internal dict."""
    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._regime_multipliers = {}

        processor.set_regime_multiplier("NSE:RELIANCE", 2.0)
        assert processor._regime_multipliers["NSE:RELIANCE"] == 2.0


@pytest.mark.asyncio
async def test_clear_regime_multipliers():
    """clear_regime_multipliers() empties the dict."""
    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._regime_multipliers = {"NSE:RELIANCE": 2.0, "NSE:TCS": 1.5}

        processor.clear_regime_multipliers()
        assert processor._regime_multipliers == {}


@pytest.mark.asyncio
async def test_poll_regime_reads_redis_and_maps_multipliers():
    """Polling reads regime:state:* from Redis and maps to multipliers."""
    import orjson

    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._regime_multipliers = {}
        processor._shutdown_event = asyncio.Event()
        processor._redis_manager = MagicMock()

        # Mock Redis with one regime key
        mock_redis = AsyncMock()

        async def fake_scan_iter(pattern):
            yield b"regime:state:NSE:RELIANCE"

        mock_redis.scan_iter = fake_scan_iter
        mock_redis.get = AsyncMock(return_value=orjson.dumps({
            "regime": "CRISIS",
            "confidence": 0.9,
            "hurst": 0.3,
        }))
        processor._redis_manager.get = AsyncMock(return_value=mock_redis)

        # Run one poll cycle then shutdown
        async def run_one_cycle():
            # Override sleep to trigger shutdown after first iteration
            original_sleep = asyncio.sleep
            call_count = 0

            async def mock_sleep(delay):
                nonlocal call_count
                call_count += 1
                if call_count >= 1:
                    processor._shutdown_event.set()
                await original_sleep(0)

            with patch("asyncio.sleep", mock_sleep):
                await processor._poll_regime_state(interval=0.1)

        await run_one_cycle()

        # CRISIS maps to 2.0
        assert processor._regime_multipliers.get("NSE:RELIANCE") == 2.0


@pytest.mark.asyncio
async def test_poll_regime_handles_redis_error():
    """Polling continues after Redis errors."""
    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._regime_multipliers = {}
        processor._shutdown_event = asyncio.Event()
        processor._redis_manager = MagicMock()
        processor._redis_manager.get = AsyncMock(side_effect=ConnectionError("Redis down"))

        # Run one cycle with error, then shutdown
        async def run_with_error():
            call_count = 0
            original_sleep = asyncio.sleep

            async def mock_sleep(delay):
                nonlocal call_count
                call_count += 1
                if call_count >= 1:
                    processor._shutdown_event.set()
                await original_sleep(0)

            with patch("asyncio.sleep", mock_sleep):
                await processor._poll_regime_state(interval=0.1)

        # Should not raise
        await run_with_error()
        # Multipliers remain empty (Redis failed)
        assert processor._regime_multipliers == {}

"""Tests for RegimeStatePublisher — Redis publisher for regime and sector state."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest


@pytest.mark.asyncio
async def test_publishes_on_regime_change() -> None:
    """publish_regime writes regime state JSON to Redis with correct key."""
    from src.services.regime_publisher import RegimeStatePublisher

    mock_redis_client = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    publisher = RegimeStatePublisher(
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    await publisher.publish_regime(
        symbol="RELIANCE",
        regime="trending_up",
        confidence=0.85,
        hurst=0.65,
    )

    mock_redis_manager.get.assert_awaited_once_with(2)
    mock_redis_client.set.assert_awaited_once()
    call_args = mock_redis_client.set.call_args
    assert call_args[0][0] == "regime:state:RELIANCE"

    # Verify JSON payload contains all required fields
    payload = json.loads(call_args[0][1])
    assert payload["regime"] == "trending_up"
    assert payload["confidence"] == 0.85
    assert payload["hurst"] == 0.65
    assert "timestamp" in payload


@pytest.mark.asyncio
async def test_ttl_verification() -> None:
    """Both regime and sector keys use 300s TTL."""
    from src.services.regime_publisher import RegimeStatePublisher

    mock_redis_client = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    publisher = RegimeStatePublisher(
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    # Publish regime
    await publisher.publish_regime(
        symbol="TCS",
        regime="crisis",
        confidence=0.9,
        hurst=0.3,
    )
    regime_call = mock_redis_client.set.call_args
    assert regime_call[1]["ex"] == 300, "Regime key TTL must be 300s"

    mock_redis_client.reset_mock()

    # Publish sector
    await publisher.publish_sector(
        sector="NIFTY BANK",
        phase="leading",
        rs=1.05,
        momentum=1.02,
    )
    sector_call = mock_redis_client.set.call_args
    assert sector_call[0][0] == "regime:sector:NIFTY BANK"
    assert sector_call[1]["ex"] == 300, "Sector key TTL must be 300s"

    # Verify sector payload
    payload = json.loads(sector_call[0][1])
    assert payload["phase"] == "leading"
    assert payload["rs"] == 1.05
    assert payload["momentum"] == 1.02
    assert "timestamp" in payload


@pytest.mark.asyncio
async def test_publish_skipped_when_no_redis_manager() -> None:
    """publish_regime and publish_sector silently return when redis_manager is None."""
    from src.services.regime_publisher import RegimeStatePublisher

    publisher = RegimeStatePublisher(redis_manager=None, redis_db=2)

    # Should not raise
    await publisher.publish_regime("RELIANCE", "crisis", 0.9, 0.3)
    await publisher.publish_sector("NIFTY BANK", "leading", 1.05, 1.02)


@pytest.mark.asyncio
async def test_publish_error_is_swallowed() -> None:
    """Redis errors are logged but never propagated (never crash the caller)."""
    from src.services.regime_publisher import RegimeStatePublisher

    mock_redis_client = AsyncMock()
    mock_redis_client.set = AsyncMock(side_effect=ConnectionError("Redis down"))
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    publisher = RegimeStatePublisher(
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    # Should not raise
    await publisher.publish_regime("RELIANCE", "trending_up", 0.85, 0.65)
    await publisher.publish_sector("NIFTY BANK", "leading", 1.05, 1.02)


@pytest.mark.asyncio
async def test_rate_limit_suppresses_duplicate_regime() -> None:
    """Same regime for a symbol is suppressed unless tick counter hits 100."""
    from src.services.regime_publisher import RegimeStatePublisher

    mock_redis_client = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    publisher = RegimeStatePublisher(
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    # First publish — always goes through (regime change from None)
    await publisher.publish_regime("RELIANCE", "trending_up", 0.85, 0.65)
    assert mock_redis_client.set.await_count == 1

    # Same regime again — suppressed
    await publisher.publish_regime("RELIANCE", "trending_up", 0.85, 0.65)
    assert mock_redis_client.set.await_count == 1  # still 1

    # Different regime — goes through (regime change)
    await publisher.publish_regime("RELIANCE", "crisis", 0.95, 0.3)
    assert mock_redis_client.set.await_count == 2


@pytest.mark.asyncio
async def test_rate_limit_publishes_at_100_tick_boundary() -> None:
    """Even without regime change, publish every 100 ticks per symbol."""
    from src.services.regime_publisher import RegimeStatePublisher

    mock_redis_client = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    publisher = RegimeStatePublisher(
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    # First publish (tick 1) — goes through
    await publisher.publish_regime("RELIANCE", "trending_up", 0.85, 0.65)
    assert mock_redis_client.set.await_count == 1

    # Ticks 2-99 suppressed (same regime)
    for _ in range(98):
        await publisher.publish_regime("RELIANCE", "trending_up", 0.85, 0.65)
    assert mock_redis_client.set.await_count == 1

    # Tick 100 — publishes due to tick boundary
    await publisher.publish_regime("RELIANCE", "trending_up", 0.85, 0.65)
    assert mock_redis_client.set.await_count == 2


@pytest.mark.asyncio
async def test_rate_limit_per_symbol_isolation() -> None:
    """Tick counters are isolated per symbol."""
    from src.services.regime_publisher import RegimeStatePublisher

    mock_redis_client = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    publisher = RegimeStatePublisher(
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    # First publish for RELIANCE
    await publisher.publish_regime("RELIANCE", "trending_up", 0.85, 0.65)
    assert mock_redis_client.set.await_count == 1

    # Same regime suppressed for RELIANCE
    await publisher.publish_regime("RELIANCE", "trending_up", 0.85, 0.65)
    assert mock_redis_client.set.await_count == 1

    # First publish for TCS — goes through (different symbol)
    await publisher.publish_regime("TCS", "trending_up", 0.80, 0.60)
    assert mock_redis_client.set.await_count == 2

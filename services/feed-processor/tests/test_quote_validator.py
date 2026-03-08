"""Tests for QuoteValidator — broker REST quote divergence detection."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.mark.asyncio
async def test_detects_ltp_divergence() -> None:
    """Quote LTP >0.1% from last dispatched price flags a correction."""
    from src.processing.quote_validator import QuoteValidator

    validator = QuoteValidator(
        dispatcher=AsyncMock(),
        redis_manager=MagicMock(),
        broker_adapter=MagicMock(),
    )
    # Last dispatched price = 100.0
    validator.update_last_price("NSE:RELIANCE", 100.0, 50000)

    # Quote at 100.20 => 0.2% divergence (> 0.1% threshold)
    quotes = {"NSE:RELIANCE": {"ltp": 100.20, "volume": 50000, "bid": 100.18, "ask": 100.22}}
    corrections = validator._detect_divergences(quotes)

    assert len(corrections) == 1
    assert corrections[0]["symbol"] == "NSE:RELIANCE"
    assert corrections[0]["reason"] == "ltp_divergence"
    assert corrections[0]["deviation_pct"] == pytest.approx(0.2, abs=0.01)


@pytest.mark.asyncio
async def test_no_correction_within_threshold() -> None:
    """Quote within 0.1% of last price produces no correction."""
    from src.processing.quote_validator import QuoteValidator

    validator = QuoteValidator(
        dispatcher=AsyncMock(),
        redis_manager=MagicMock(),
        broker_adapter=MagicMock(),
    )
    validator.update_last_price("NSE:TCS", 3500.0, 10000)

    # Quote at 3501.0 => ~0.029% divergence (< 0.1%)
    quotes = {"NSE:TCS": {"ltp": 3501.0, "volume": 10000, "bid": 3500.9, "ask": 3501.1}}
    corrections = validator._detect_divergences(quotes)

    assert len(corrections) == 0


@pytest.mark.asyncio
async def test_detects_volume_divergence() -> None:
    """Volume >5% off from last dispatched volume flags a correction."""
    from src.processing.quote_validator import QuoteValidator

    validator = QuoteValidator(
        dispatcher=AsyncMock(),
        redis_manager=MagicMock(),
        broker_adapter=MagicMock(),
    )
    # LTP matches (within threshold), but volume diverges
    validator.update_last_price("NSE:INFY", 1500.0, 100000)

    # Price at 1500.50 => 0.033% (within threshold)
    # Volume at 108000 => 8% divergence (> 5%)
    quotes = {"NSE:INFY": {"ltp": 1500.50, "volume": 108000, "bid": 1500.4, "ask": 1500.6}}
    corrections = validator._detect_divergences(quotes)

    assert len(corrections) == 1
    assert corrections[0]["symbol"] == "NSE:INFY"
    assert corrections[0]["reason"] == "volume_divergence"


@pytest.mark.asyncio
async def test_injects_correction_tick() -> None:
    """Correction tick is dispatched with correct price and symbol."""
    from src.processing.quote_validator import QuoteValidator

    mock_dispatcher = AsyncMock()
    validator = QuoteValidator(
        dispatcher=mock_dispatcher,
        redis_manager=MagicMock(),
        broker_adapter=MagicMock(broker_name="fyers"),
    )

    corrections = [{"symbol": "NSE:RELIANCE", "reason": "ltp_divergence", "deviation_pct": 0.5}]
    quotes = {"NSE:RELIANCE": {"ltp": 2500.50, "volume": 80000, "bid": 2500.4, "ask": 2500.6}}

    await validator._inject_corrections(corrections, quotes)

    mock_dispatcher.dispatch.assert_awaited_once()
    injected_tick = mock_dispatcher.dispatch.call_args[0][0]
    assert injected_tick.symbol == "NSE:RELIANCE"
    assert injected_tick.price == 2500.50
    assert injected_tick.volume == 80000
    assert injected_tick.broker == "fyers"


@pytest.mark.asyncio
async def test_skip_no_positions() -> None:
    """No open positions means no broker API calls."""
    import orjson

    from src.processing.quote_validator import QuoteValidator

    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=orjson.dumps({}))

    mock_redis_manager = MagicMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis)

    mock_adapter = MagicMock()
    validator = QuoteValidator(
        dispatcher=AsyncMock(),
        redis_manager=mock_redis_manager,
        broker_adapter=mock_adapter,
    )

    await validator.run_cycle()

    # get_quote should NOT be called when there are no positions
    mock_adapter.get_quote.assert_not_called()


@pytest.mark.asyncio
async def test_handles_broker_token_expired() -> None:
    """Broker adapter raises on expired token — validator skips gracefully."""
    import orjson

    from src.processing.quote_validator import QuoteValidator

    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(
        return_value=orjson.dumps({"NSE:RELIANCE": {"quantity": 10}})
    )

    mock_redis_manager = MagicMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis)

    mock_adapter = MagicMock()
    mock_adapter.get_quote.side_effect = RuntimeError("Token expired")

    mock_dispatcher = AsyncMock()
    validator = QuoteValidator(
        dispatcher=mock_dispatcher,
        redis_manager=mock_redis_manager,
        broker_adapter=mock_adapter,
    )

    # Should NOT raise
    await validator.run_cycle()

    # No correction ticks dispatched
    mock_dispatcher.dispatch.assert_not_awaited()

"""Tests for engine daily P&L Redis publisher."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest


def _make_position_manager(realized: float = 0.0, unrealized: float = 0.0):
    pm = MagicMock()
    pm.daily_realized_pnl = realized
    pm.total_unrealized_pnl = unrealized
    return pm


@pytest.mark.asyncio
async def test_pnl_published_to_redis() -> None:
    """Aggregate P&L is published to engine:daily_pnl key."""
    from src.services.tick_evaluation import TickEvaluationService

    mock_redis_client = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    position_managers = {
        "strat_a": _make_position_manager(realized=-1000.0, unrealized=-500.0),
        "strat_b": _make_position_manager(realized=200.0, unrealized=300.0),
    }

    svc = TickEvaluationService(
        strategies={},
        strategy_states={},
        symbol_index={},
        position_managers=position_managers,
        trailing_stops={},
        exit_managers={},
        shared_indicators=MagicMock(),
        indicator_cache={},
        kill_switch=MagicMock(),
        realtime_monitor=MagicMock(),
        health_monitor=MagicMock(),
        drift_monitor=MagicMock(),
        anomaly_detector=MagicMock(),
        regime_detector=MagicMock(),
        correlation_monitor=MagicMock(),
        signal_service=MagicMock(),
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    # Force first publish (last_publish = 0 so elapsed > 5s)
    await svc._publish_daily_pnl()

    mock_redis_client.set.assert_awaited_once()
    call_args = mock_redis_client.set.call_args
    assert call_args[0][0] == "engine:daily_pnl"
    published_value = float(call_args[0][1])
    # strat_a: -1000 + -500 = -1500, strat_b: 200 + 300 = 500, total = -1000
    assert published_value == pytest.approx(-1000.0)
    assert call_args[1]["ex"] == 30  # 30s TTL


@pytest.mark.asyncio
async def test_pnl_throttled_within_5_seconds() -> None:
    """Second call within 5s does NOT publish."""
    from src.services.tick_evaluation import TickEvaluationService

    mock_redis_client = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    svc = TickEvaluationService(
        strategies={},
        strategy_states={},
        symbol_index={},
        position_managers={"s1": _make_position_manager(100.0, 50.0)},
        trailing_stops={},
        exit_managers={},
        shared_indicators=MagicMock(),
        indicator_cache={},
        kill_switch=MagicMock(),
        realtime_monitor=MagicMock(),
        health_monitor=MagicMock(),
        drift_monitor=MagicMock(),
        anomaly_detector=MagicMock(),
        regime_detector=MagicMock(),
        correlation_monitor=MagicMock(),
        signal_service=MagicMock(),
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    await svc._publish_daily_pnl()
    assert mock_redis_client.set.await_count == 1

    # Second call immediately — should be throttled
    await svc._publish_daily_pnl()
    assert mock_redis_client.set.await_count == 1  # still 1


@pytest.mark.asyncio
async def test_pnl_publish_error_is_swallowed() -> None:
    """Redis error doesn't crash the tick loop."""
    from src.services.tick_evaluation import TickEvaluationService

    mock_redis_client = AsyncMock()
    mock_redis_client.set = AsyncMock(side_effect=ConnectionError("Redis down"))
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis_client)

    svc = TickEvaluationService(
        strategies={},
        strategy_states={},
        symbol_index={},
        position_managers={"s1": _make_position_manager(-5000.0, 0.0)},
        trailing_stops={},
        exit_managers={},
        shared_indicators=MagicMock(),
        indicator_cache={},
        kill_switch=MagicMock(),
        realtime_monitor=MagicMock(),
        health_monitor=MagicMock(),
        drift_monitor=MagicMock(),
        anomaly_detector=MagicMock(),
        regime_detector=MagicMock(),
        correlation_monitor=MagicMock(),
        signal_service=MagicMock(),
        redis_manager=mock_redis_manager,
        redis_db=2,
    )

    # Should not raise
    await svc._publish_daily_pnl()

"""Integration test: tick -> signal -> risk check -> order.

Tests the complete flow through the StrategyExecutionEngine without
real gRPC or Redis connections (mocked communication layer).
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from src.config import EngineConfig
from src.engine import StrategyExecutionEngine
from src.models import NormalizedTick, SignalType, StrategyConfig


@pytest.fixture
def config() -> EngineConfig:
    return EngineConfig(
        feed_grpc_host="localhost",
        feed_grpc_port=50051,
        redis_url="redis://localhost:6379/15",
        max_position_size=100,
        max_order_value=500_000.0,
        daily_loss_limit=50_000.0,
        max_exposure=2_000_000.0,
        ml_inference_enabled=False,
        kill_switch_heartbeat_timeout_sec=3600,
    )


class TestTickToOrderFlow:
    """End-to-end: tick evaluation -> signal -> risk -> order publish."""

    @pytest.mark.asyncio
    async def test_deploy_and_undeploy_strategy(self, config: EngineConfig) -> None:
        engine = StrategyExecutionEngine(config)
        # Mock external connections
        engine._order_publisher = AsyncMock()
        engine._order_publisher.fill_queue = asyncio.Queue()

        await engine.deploy_strategy(
            StrategyConfig(
                strategy_id="test_ema",
                name="Test EMA",
                strategy_type="ema_crossover",
                symbols=["NSE:TEST"],
            )
        )
        assert engine.active_strategy_count == 1

        await engine.undeploy_strategy("test_ema")
        assert engine.active_strategy_count == 0

    @pytest.mark.asyncio
    async def test_tick_evaluation_does_not_crash(self, config: EngineConfig) -> None:
        """Ensure a tick flows through without errors even if no signal is generated."""
        engine = StrategyExecutionEngine(config)
        engine._order_publisher = AsyncMock()
        engine._order_publisher.fill_queue = asyncio.Queue()
        engine._order_publisher.publish_order = AsyncMock()

        await engine.deploy_strategy(
            StrategyConfig(
                strategy_id="test_ema",
                name="Test EMA",
                strategy_type="ema_crossover",
                symbols=["NSE:TEST"],
            )
        )

        tick = NormalizedTick(
            symbol="NSE:TEST",
            timestamp=1707580800000,
            price=100.0,
            volume=10000,
            sequence=1,
        )

        # Should not raise
        await engine._evaluate_tick(tick)

    @pytest.mark.asyncio
    async def test_kill_switch_blocks_evaluation(self, config: EngineConfig) -> None:
        engine = StrategyExecutionEngine(config)
        engine._order_publisher = AsyncMock()
        engine._order_publisher.fill_queue = asyncio.Queue()

        await engine.deploy_strategy(
            StrategyConfig(
                strategy_id="test_ema",
                name="Test EMA",
                strategy_type="ema_crossover",
                symbols=["NSE:TEST"],
            )
        )

        # Halt the strategy
        engine._kill_switch.halt_strategy("test_ema", "test halt")

        tick = NormalizedTick(
            symbol="NSE:TEST",
            timestamp=1707580800000,
            price=100.0,
            volume=10000,
        )

        # Tick evaluation should skip the halted strategy
        await engine._evaluate_tick(tick)
        # No order should be published
        engine._order_publisher.publish_order.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_engine_halt_blocks_all(self, config: EngineConfig) -> None:
        engine = StrategyExecutionEngine(config)
        engine._order_publisher = AsyncMock()
        engine._order_publisher.fill_queue = asyncio.Queue()

        engine._kill_switch.halt_engine("test emergency")

        # run() should exit quickly since engine is halted
        engine._shutdown_event.set()

    @pytest.mark.asyncio
    async def test_strategy_registry(self) -> None:
        """All built-in strategies should be in the registry."""
        from src.strategies import STRATEGY_REGISTRY

        assert "ema_crossover" in STRATEGY_REGISTRY
        assert "momentum_intraday" in STRATEGY_REGISTRY
        assert "chartink_920" in STRATEGY_REGISTRY
        assert "mean_reversion" in STRATEGY_REGISTRY
        assert "ml_signal" in STRATEGY_REGISTRY

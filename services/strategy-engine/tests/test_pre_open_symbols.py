"""Tests for WP3 — brain publishes engine:active_symbols at pre-open.

Verifies:
  - engine:active_symbols written to Redis DB 2
  - engine:symbols_updated notification published
  - Graceful degradation on Redis failure
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_engine_mock(
    strategies: dict | None = None,
    strategy_configs: dict | None = None,
) -> MagicMock:
    """Create a minimal engine mock with redis_manager."""
    engine = MagicMock()
    engine._strategies = strategies or {}
    engine._strategy_configs = strategy_configs or {}
    engine._config = MagicMock()
    engine._config.database_url = "postgresql://test"
    engine._config.redis_session_db = 2
    engine._redis_manager = MagicMock()
    engine._shared_indicators = MagicMock()
    engine._grpc_consumer = MagicMock()
    engine._grpc_consumer.update_symbols = MagicMock()
    engine._eod_handler = MagicMock()
    engine._eod_handler.reset_daily = MagicMock()
    engine.portfolio = MagicMock()
    engine.portfolio.reset_daily = MagicMock()
    engine.health_monitor = MagicMock()
    engine.kill_switch = MagicMock()
    engine.kill_switch.is_engine_halted = MagicMock(return_value=False)
    engine.kill_switch.halted_strategies = set()
    engine._drift_monitor = MagicMock()
    engine._anomaly_detector = MagicMock()
    engine._stat_validator = MagicMock()
    engine._regime_detector = MagicMock()
    engine._correlation_monitor = MagicMock()
    engine._sector_rotation = MagicMock()
    engine._mwcb_monitor = MagicMock()
    engine._indicator_cache = MagicMock()
    engine._pre_trade = MagicMock()
    engine._pre_trade._dup_check = MagicMock()
    engine._pre_trade._dup_check._recent_keys = MagicMock()
    engine._daily_ohlc_provider = MagicMock()
    engine._fundamental_provider = MagicMock()
    engine._fundamental_provider.refresh = AsyncMock()
    engine._model_server = MagicMock()
    engine._model_server.restore_accuracy = AsyncMock()
    engine._universe_subscriber = MagicMock()
    engine._universe_subscriber.refresh = AsyncMock(return_value=False)
    engine._universe_subscriber.has_rankings = False
    engine._universe_subscriber.top_symbols = []
    engine._pyramid_mode_manager = MagicMock()
    engine._pyramid_mode_manager.mode = "disabled"
    engine._strategy_health_managers = {}
    engine._adaptive_risk_manager = MagicMock()
    engine._identity_service = MagicMock()
    engine._identity_service._refreshers = []
    engine._live_multi_tf_computer = MagicMock()
    engine.performance_tracker = MagicMock()
    engine.active_strategy_count = 0
    engine._kafka_producer = None
    return engine


def _make_strategy_config(strategy_id: str, symbols: list[str]) -> MagicMock:
    cfg = MagicMock()
    cfg.strategy_id = strategy_id
    cfg.symbols = symbols
    return cfg


class TestPreOpenPublishesActiveSymbols:
    @pytest.mark.asyncio
    async def test_pre_open_publishes_active_symbols(self) -> None:
        """Should write engine:active_symbols to Redis DB 2."""
        from src.lifecycle.daily_orchestrator import DailyOrchestrator

        cfg1 = _make_strategy_config("strat1", ["NSE:RELIANCE", "NSE:TCS"])
        cfg2 = _make_strategy_config("strat2", ["NSE:TCS", "NSE:INFY"])

        engine = _make_engine_mock(
            strategies={"strat1": MagicMock(), "strat2": MagicMock()},
            strategy_configs={"strat1": cfg1, "strat2": cfg2},
        )

        mock_redis = AsyncMock()
        engine._redis_manager.get = AsyncMock(return_value=mock_redis)

        orch = DailyOrchestrator(engine)

        # Patch out warmup and other steps
        with patch.object(orch, "_pre_market", new_callable=AsyncMock):
            # Mock warmup manager
            with patch("src.lifecycle.daily_orchestrator.WarmupManager") as wm_cls:
                wm_instance = MagicMock()
                wm_instance.warmup_all = AsyncMock(return_value={})
                wm_cls.return_value = wm_instance

                await orch._pre_open()

        # Verify Redis DB 2 was requested
        engine._redis_manager.get.assert_called_with(2)

        # Verify SET was called with engine:active_symbols
        set_calls = [
            c for c in mock_redis.set.call_args_list
            if c.args[0] == "engine:active_symbols"
        ]
        assert len(set_calls) == 1
        written_symbols = json.loads(set_calls[0].args[1])
        assert isinstance(written_symbols, list)
        # Should contain unique symbols from both strategy configs
        assert "NSE:RELIANCE" in written_symbols
        assert "NSE:TCS" in written_symbols
        assert "NSE:INFY" in written_symbols

    @pytest.mark.asyncio
    async def test_pre_open_publishes_symbols_updated_notification(self) -> None:
        """Should publish engine:symbols_updated via Redis pub/sub."""
        from src.lifecycle.daily_orchestrator import DailyOrchestrator

        cfg1 = _make_strategy_config("strat1", ["NSE:RELIANCE"])

        engine = _make_engine_mock(
            strategies={"strat1": MagicMock()},
            strategy_configs={"strat1": cfg1},
        )

        mock_redis = AsyncMock()
        engine._redis_manager.get = AsyncMock(return_value=mock_redis)

        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.WarmupManager") as wm_cls:
            wm_instance = MagicMock()
            wm_instance.warmup_all = AsyncMock(return_value={})
            wm_cls.return_value = wm_instance

            await orch._pre_open()

        # Verify PUBLISH was called with engine:symbols_updated
        publish_calls = [
            c for c in mock_redis.publish.call_args_list
            if c.args[0] == "engine:symbols_updated"
        ]
        assert len(publish_calls) == 1
        published_symbols = json.loads(publish_calls[0].args[1])
        assert "NSE:RELIANCE" in published_symbols

    @pytest.mark.asyncio
    async def test_pre_open_graceful_on_redis_failure(self) -> None:
        """Redis failure should log warning but not crash pre-open."""
        from src.lifecycle.daily_orchestrator import DailyOrchestrator

        cfg1 = _make_strategy_config("strat1", ["NSE:RELIANCE"])

        engine = _make_engine_mock(
            strategies={"strat1": MagicMock()},
            strategy_configs={"strat1": cfg1},
        )

        # Make Redis raise on get(2)
        engine._redis_manager.get = AsyncMock(
            side_effect=ConnectionError("Redis down"),
        )

        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.WarmupManager") as wm_cls:
            wm_instance = MagicMock()
            wm_instance.warmup_all = AsyncMock(return_value={})
            wm_cls.return_value = wm_instance

            # Should NOT raise — the try/except around step 2b absorbs the error
            await orch._pre_open()

        # Pre-open completed without crash
        # (grpc_consumer.update_symbols was called before the Redis step)
        engine._grpc_consumer.update_symbols.assert_called_once()

    @pytest.mark.asyncio
    async def test_pre_open_merges_universe_symbols(self) -> None:
        """Universe subscriber symbols should be merged into active set."""
        from src.lifecycle.daily_orchestrator import DailyOrchestrator

        cfg1 = _make_strategy_config("strat1", ["NSE:RELIANCE"])

        engine = _make_engine_mock(
            strategies={"strat1": MagicMock()},
            strategy_configs={"strat1": cfg1},
        )

        # Universe subscriber has additional symbols from guru ranking
        engine._universe_subscriber.top_symbols = [
            "NSE:COFORGE", "NSE:AFFLE", "NSE:ONGC",
        ]

        mock_redis = AsyncMock()
        engine._redis_manager.get = AsyncMock(return_value=mock_redis)

        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.WarmupManager") as wm_cls:
            wm_instance = MagicMock()
            wm_instance.warmup_all = AsyncMock(return_value={})
            wm_cls.return_value = wm_instance

            await orch._pre_open()

        # Verify published symbols include BOTH strategy config + universe
        set_calls = [
            c for c in mock_redis.set.call_args_list
            if c.args[0] == "engine:active_symbols"
        ]
        assert len(set_calls) == 1
        written_symbols = json.loads(set_calls[0].args[1])
        assert "NSE:RELIANCE" in written_symbols   # from strategy config
        assert "NSE:COFORGE" in written_symbols     # from universe
        assert "NSE:AFFLE" in written_symbols       # from universe
        assert "NSE:ONGC" in written_symbols        # from universe

    @pytest.mark.asyncio
    async def test_pre_open_works_without_universe_symbols(self) -> None:
        """Pre-open should work normally when universe subscriber has no symbols."""
        from src.lifecycle.daily_orchestrator import DailyOrchestrator

        cfg1 = _make_strategy_config("strat1", ["NSE:RELIANCE", "NSE:TCS"])

        engine = _make_engine_mock(
            strategies={"strat1": MagicMock()},
            strategy_configs={"strat1": cfg1},
        )

        # Empty universe — no guru ranking available
        engine._universe_subscriber.top_symbols = []

        mock_redis = AsyncMock()
        engine._redis_manager.get = AsyncMock(return_value=mock_redis)

        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.WarmupManager") as wm_cls:
            wm_instance = MagicMock()
            wm_instance.warmup_all = AsyncMock(return_value={})
            wm_cls.return_value = wm_instance

            await orch._pre_open()

        # Should still publish original strategy symbols
        set_calls = [
            c for c in mock_redis.set.call_args_list
            if c.args[0] == "engine:active_symbols"
        ]
        assert len(set_calls) == 1
        written_symbols = json.loads(set_calls[0].args[1])
        assert "NSE:RELIANCE" in written_symbols
        assert "NSE:TCS" in written_symbols
        assert len(written_symbols) == 2  # No extras from universe

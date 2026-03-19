"""Tests for DailyOrchestrator phase handlers."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.lifecycle.daily_orchestrator import (
    DailyOrchestrator,
    MarketPhase,
)

# ── Helpers ───────────────────────────────────────────────────────────


def _make_engine_mock() -> MagicMock:
    """Create a mock StrategyExecutionEngine with all fields the orchestrator accesses."""
    engine = MagicMock()

    # Strategy state
    engine._strategies = {"s1": MagicMock(), "s2": MagicMock()}
    engine._strategy_configs = {
        "s1": MagicMock(strategy_id="s1", symbols=["NSE:RELIANCE-EQ"]),
        "s2": MagicMock(strategy_id="s2", symbols=["NSE:NIFTY50-INDEX"]),
    }
    engine._strategy_states = {"s1": MagicMock(), "s2": MagicMock()}
    engine.active_strategy_count = 2

    # EOD handler
    engine._eod_handler = MagicMock()
    engine._eod_handler._squared_off_today = False
    engine._eod_handler.execute_squareoff = AsyncMock()
    engine._eod_handler.reset_daily = MagicMock()

    # Portfolio
    engine.portfolio = MagicMock()
    engine.portfolio.reset_daily = MagicMock()

    # Health monitor
    engine.health_monitor = MagicMock()
    engine.health_monitor.reset_daily = MagicMock()

    # Performance tracker
    engine.performance_tracker = MagicMock()
    engine.performance_tracker.reset_daily = MagicMock()
    engine.performance_tracker.end_of_day = MagicMock()
    engine.performance_tracker.snapshot_all = MagicMock(return_value=[
        {"strategy_id": "s1", "total_pnl": 100.0},
    ])
    perf_s1 = MagicMock(total_trades=5, total_pnl=100.0)
    perf_s2 = MagicMock(total_trades=3, total_pnl=-20.0)
    engine.performance_tracker.get_all_performances = MagicMock(
        return_value={"s1": perf_s1, "s2": perf_s2},
    )

    # Kill switch
    engine.kill_switch = MagicMock()
    engine.kill_switch.is_engine_halted = MagicMock(return_value=False)
    engine.kill_switch.halted_strategies = set()
    engine.kill_switch.resume_engine = MagicMock()
    engine.kill_switch.resume_strategy = MagicMock()
    engine.kill_switch.heartbeat = MagicMock()

    # ML monitors
    engine._drift_monitor = MagicMock()
    engine._drift_monitor.reset = MagicMock()
    engine._anomaly_detector = MagicMock()
    engine._anomaly_detector.reset = MagicMock()

    # Indicator cache & shared indicators
    engine._indicator_cache = {"NSE:RELIANCE-EQ": {"rsi_14": 55.0}}
    engine._shared_indicators = MagicMock()
    engine._shared_indicators.reset = MagicMock()

    # Pre-trade validator
    engine._pre_trade = MagicMock()
    engine._pre_trade._dup_check = MagicMock()
    engine._pre_trade._dup_check._recent_keys = {"key1": 123.0}
    engine._pre_trade.max_position_size = 1000
    engine._pre_trade.max_order_value = 500_000.0
    engine._pre_trade.max_price_deviation_pct = 5.0
    engine._pre_trade.max_exposure = 2_000_000.0

    # Position managers
    pm1 = MagicMock()
    pm1.daily_realized_pnl = Decimal("150.50")
    pm2 = MagicMock()
    pm2.daily_realized_pnl = Decimal("-30.00")
    engine._position_managers = {"s1": pm1, "s2": pm2}

    # Config
    engine._config = MagicMock()
    engine._config.database_url = "postgresql://test:test@localhost:5432/test"
    engine._config.redis_session_db = 2

    # Fundamental provider
    engine._fundamental_provider = MagicMock()
    engine._fundamental_provider.refresh = AsyncMock()

    # Identity service (Phase 12 — broker token management)
    engine._identity_service = AsyncMock()

    # gRPC consumer
    engine._grpc_consumer = MagicMock()
    engine._grpc_consumer.update_symbols = MagicMock()
    engine._grpc_consumer.stop = AsyncMock()

    # Redis manager
    redis_mock = AsyncMock()
    redis_mock.set = AsyncMock()
    engine._redis_manager = MagicMock()
    engine._redis_manager.get = AsyncMock(return_value=redis_mock)

    # Kafka producer
    engine._kafka_producer = None

    # Deploy / undeploy
    engine.deploy_strategy = AsyncMock()
    engine.undeploy_strategy = AsyncMock()
    engine.start_tick_consumer = AsyncMock()
    engine._recover_positions = AsyncMock()

    return engine


# ── Pre-Market Tests ──────────────────────────────────────────────────


class TestPreMarket:
    @pytest.mark.asyncio
    async def test_resets_daily_state(self) -> None:
        """Verify all daily counters get reset."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.DatabaseReader") as MockDB:
            mock_db = AsyncMock()
            mock_db.load_strategies = AsyncMock(return_value=[])
            mock_db.load_risk_policies = AsyncMock(return_value=[])
            MockDB.return_value = mock_db

            await orch._pre_market()

        engine._eod_handler.reset_daily.assert_called_once()
        engine.portfolio.reset_daily.assert_called_once()
        engine.health_monitor.reset_daily.assert_called_once()
        engine.performance_tracker.reset_daily.assert_any_call("s1")
        engine.performance_tracker.reset_daily.assert_any_call("s2")
        engine._drift_monitor.reset.assert_called_once()
        engine._anomaly_detector.reset.assert_called_once()
        assert engine._indicator_cache == {}
        assert engine._pre_trade._dup_check._recent_keys == {}

    @pytest.mark.asyncio
    async def test_resumes_kill_switch(self) -> None:
        """Verify kill switch is resumed when halted with a safe reason."""
        engine = _make_engine_mock()
        engine.kill_switch.is_engine_halted.return_value = True
        engine.kill_switch.halt_reason = "eod"
        engine.kill_switch.halted_strategies = {"s1"}
        engine.kill_switch.strategy_halt_reason = MagicMock(return_value="eod")
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.DatabaseReader") as MockDB:
            mock_db = AsyncMock()
            mock_db.load_strategies = AsyncMock(return_value=[])
            mock_db.load_risk_policies = AsyncMock(return_value=[])
            MockDB.return_value = mock_db

            await orch._pre_market()

        engine.kill_switch.resume_engine.assert_called_once()
        engine.kill_switch.resume_strategy.assert_called_once_with("s1")

    @pytest.mark.asyncio
    async def test_reloads_strategies_from_db(self) -> None:
        """Verify new strategies are deployed and removed ones are undeployed."""
        engine = _make_engine_mock()
        # s1 already deployed, s2 already deployed
        # DB returns s1 (kept) and s3 (new) — s2 should be undeployed
        new_cfg = MagicMock(strategy_id="s3", strategy_type="ema_crossover", symbols=["NSE:TCS-EQ"])
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.DatabaseReader") as MockDB:
            mock_db = AsyncMock()
            mock_db.load_strategies = AsyncMock(return_value=[
                MagicMock(strategy_id="s1"),
                new_cfg,
            ])
            mock_db.load_risk_policies = AsyncMock(return_value=[])
            MockDB.return_value = mock_db

            await orch._pre_market()

        engine.undeploy_strategy.assert_called_once_with("s2")
        engine.deploy_strategy.assert_called_once_with(new_cfg)

    @pytest.mark.asyncio
    async def test_reloads_risk_policies(self) -> None:
        """Verify pre-trade validator fields are updated from DB policy."""
        engine = _make_engine_mock()
        policy = MagicMock()
        policy.scope = "global"
        policy.engine.max_position_size = 500
        policy.max_order_value_inr = 250_000.0
        policy.engine.max_price_deviation_pct = 3.0
        policy.engine.max_exposure_inr = 1_000_000.0
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.DatabaseReader") as MockDB:
            mock_db = AsyncMock()
            mock_db.load_strategies = AsyncMock(return_value=[
                MagicMock(strategy_id="s1"),
                MagicMock(strategy_id="s2"),
            ])
            mock_db.load_risk_policies = AsyncMock(return_value=[policy])
            MockDB.return_value = mock_db

            await orch._pre_market()

        assert engine._pre_trade.max_position_size == 500
        assert engine._pre_trade.max_order_value == 250_000.0
        assert engine._pre_trade.max_price_deviation_pct == 3.0
        assert engine._pre_trade.max_exposure == 1_000_000.0

    @pytest.mark.asyncio
    async def test_db_failure_is_non_fatal(self) -> None:
        """Verify pre-market continues even if DB reload fails."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.DatabaseReader") as MockDB:
            MockDB.side_effect = Exception("DB connection failed")

            # Should not raise
            await orch._pre_market()

        # Daily resets should still have happened
        engine._eod_handler.reset_daily.assert_called_once()


# ── Pre-Open Tests ────────────────────────────────────────────────────


class TestPreOpen:
    @pytest.mark.asyncio
    async def test_warms_strategies(self) -> None:
        """Verify WarmupManager is called with engine strategies."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.WarmupManager") as MockWM:
            mock_wm = MagicMock()
            mock_wm.warmup_all = AsyncMock(return_value={"s1": {"NSE:RELIANCE-EQ": 200}})
            MockWM.return_value = mock_wm

            await orch._pre_open()

        mock_wm.warmup_all.assert_called_once_with(
            engine._strategies, engine._strategy_configs,
            indicator_engine=engine._shared_indicators,
        )

    @pytest.mark.asyncio
    async def test_updates_tick_subscriptions(self) -> None:
        """Verify update_symbols called on existing consumer."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.WarmupManager") as MockWM:
            mock_wm = MagicMock()
            mock_wm.warmup_all = AsyncMock(return_value={})
            MockWM.return_value = mock_wm

            await orch._pre_open()

        engine._grpc_consumer.update_symbols.assert_called_once()
        # Should contain both symbols (deduped)
        call_args = engine._grpc_consumer.update_symbols.call_args[0][0]
        assert set(call_args) == {"NSE:RELIANCE-EQ", "NSE:NIFTY50-INDEX"}

    @pytest.mark.asyncio
    async def test_starts_tick_consumer_when_none(self) -> None:
        """Verify start_tick_consumer called when no existing consumer."""
        engine = _make_engine_mock()
        engine._grpc_consumer = None
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.WarmupManager") as MockWM:
            mock_wm = MagicMock()
            mock_wm.warmup_all = AsyncMock(return_value={})
            MockWM.return_value = mock_wm

            await orch._pre_open()

        engine.start_tick_consumer.assert_called_once()

    @pytest.mark.asyncio
    async def test_position_recovery(self) -> None:
        """Verify position recovery is attempted."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        with patch("src.lifecycle.daily_orchestrator.WarmupManager") as MockWM:
            mock_wm = MagicMock()
            mock_wm.warmup_all = AsyncMock(return_value={})
            MockWM.return_value = mock_wm

            await orch._pre_open()

        engine._recover_positions.assert_called_once()


# ── Market Open Tests ─────────────────────────────────────────────────


class TestMarketOpen:
    @pytest.mark.asyncio
    async def test_activates_strategies(self) -> None:
        """Verify all strategy states set to ACTIVE."""
        engine = _make_engine_mock()
        from src.models import StrategyState
        engine._strategy_states = {"s1": StrategyState.PAUSED, "s2": StrategyState.PAUSED}
        orch = DailyOrchestrator(engine)

        await orch._market_open()

        assert engine._strategy_states["s1"] == StrategyState.ACTIVE
        assert engine._strategy_states["s2"] == StrategyState.ACTIVE

    @pytest.mark.asyncio
    async def test_heartbeat(self) -> None:
        """Verify kill switch heartbeat is called."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        await orch._market_open()

        engine.kill_switch.heartbeat.assert_called_once()


# ── EOD Tests ─────────────────────────────────────────────────────────


class TestEOD:
    @pytest.mark.asyncio
    async def test_records_daily_pnl_before_squareoff(self) -> None:
        """Verify end_of_day() called for each strategy with daily PnL."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        await orch._eod()

        engine.performance_tracker.end_of_day.assert_any_call("s1", 150.50)
        engine.performance_tracker.end_of_day.assert_any_call("s2", -30.00)

    @pytest.mark.asyncio
    async def test_executes_squareoff(self) -> None:
        """Verify squareoff is called."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        await orch._eod()

        engine._eod_handler.execute_squareoff.assert_called_once_with(engine)
        assert engine._eod_handler._squared_off_today is True

    @pytest.mark.asyncio
    async def test_skips_squareoff_if_already_done(self) -> None:
        """Verify squareoff is not called twice."""
        engine = _make_engine_mock()
        engine._eod_handler._squared_off_today = True
        orch = DailyOrchestrator(engine)

        await orch._eod()

        engine._eod_handler.execute_squareoff.assert_not_called()


# ── Post-Market Tests ─────────────────────────────────────────────────


class TestPostMarket:
    @pytest.mark.asyncio
    async def test_deactivates_strategies(self) -> None:
        """Verify strategies set to PAUSED."""
        engine = _make_engine_mock()
        from src.models import StrategyState
        engine._strategy_states = {"s1": StrategyState.ACTIVE, "s2": StrategyState.ACTIVE}
        orch = DailyOrchestrator(engine)

        await orch._post_market()

        assert engine._strategy_states["s1"] == StrategyState.PAUSED
        assert engine._strategy_states["s2"] == StrategyState.PAUSED

    @pytest.mark.asyncio
    async def test_stops_tick_consumer(self) -> None:
        """Verify gRPC consumer stopped and set to None."""
        engine = _make_engine_mock()
        consumer_mock = engine._grpc_consumer
        orch = DailyOrchestrator(engine)

        await orch._post_market()

        consumer_mock.stop.assert_called_once()
        assert engine._grpc_consumer is None

    @pytest.mark.asyncio
    async def test_publishes_daily_report(self) -> None:
        """Verify daily report published to Redis."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        await orch._post_market()

        engine._redis_manager.get.assert_any_call(2)
        redis_mock = await engine._redis_manager.get(2)
        redis_mock.set.assert_called_once()
        call_args = redis_mock.set.call_args
        assert call_args[0][0].startswith("engine:daily_report:")


# ── Overnight Tests ───────────────────────────────────────────────────


class TestOvernight:
    @pytest.mark.asyncio
    async def test_clears_indicator_buffers(self) -> None:
        """Verify shared indicators are reset."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        await orch._overnight()

        engine._shared_indicators.reset.assert_called_once()

    @pytest.mark.asyncio
    async def test_logs_daily_summary(self) -> None:
        """Verify performance summary is queried."""
        engine = _make_engine_mock()
        orch = DailyOrchestrator(engine)

        await orch._overnight()

        engine.performance_tracker.get_all_performances.assert_called_once()


# ── Lifecycle Event Tests ─────────────────────────────────────────────


class TestPublishLifecycleEvent:
    @pytest.mark.asyncio
    async def test_publishes_to_kafka(self) -> None:
        """Verify Kafka publish called when producer available."""
        engine = _make_engine_mock()
        engine._kafka_producer = MagicMock()
        engine._kafka_producer.publish_risk_event = AsyncMock()
        orch = DailyOrchestrator(engine)

        await orch._publish_lifecycle_event(MarketPhase.MARKET_OPEN)

        engine._kafka_producer.publish_risk_event.assert_called_once()
        event = engine._kafka_producer.publish_risk_event.call_args[0][0]
        assert event["event"] == "lifecycle_phase_change"
        assert event["phase"] == "market_open"

    @pytest.mark.asyncio
    async def test_graceful_when_no_kafka(self) -> None:
        """Verify no error when kafka producer is None."""
        engine = _make_engine_mock()
        engine._kafka_producer = None
        orch = DailyOrchestrator(engine)

        # Should not raise
        await orch._publish_lifecycle_event(MarketPhase.OVERNIGHT)

    @pytest.mark.asyncio
    async def test_graceful_on_kafka_failure(self) -> None:
        """Verify kafka publish failure is non-fatal."""
        engine = _make_engine_mock()
        engine._kafka_producer = MagicMock()
        engine._kafka_producer.publish_risk_event = AsyncMock(
            side_effect=Exception("Kafka down"),
        )
        orch = DailyOrchestrator(engine)

        # Should not raise
        await orch._publish_lifecycle_event(MarketPhase.EOD)


# ── Phase Change Integration ─────────────────────────────────────────


class TestOnPhaseChange:
    @pytest.mark.asyncio
    async def test_callbacks_executed(self) -> None:
        """Verify registered callbacks are called on phase change."""
        engine = _make_engine_mock()
        engine._kafka_producer = None
        orch = DailyOrchestrator(engine)

        called = []
        orch.on_phase(MarketPhase.OVERNIGHT, lambda: called.append("sync"))

        await orch._on_phase_change(MarketPhase.OVERNIGHT)

        assert "sync" in called

    @pytest.mark.asyncio
    async def test_async_callbacks_executed(self) -> None:
        """Verify async registered callbacks are awaited."""
        engine = _make_engine_mock()
        engine._kafka_producer = None
        orch = DailyOrchestrator(engine)

        called = []

        async def async_cb():
            called.append("async")

        orch.on_phase(MarketPhase.OVERNIGHT, async_cb)

        await orch._on_phase_change(MarketPhase.OVERNIGHT)

        assert "async" in called

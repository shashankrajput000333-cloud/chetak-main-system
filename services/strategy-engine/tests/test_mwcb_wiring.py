"""Tests for MWCB opening price wiring.

Covers:
1. daily_orchestrator._market_open() reads Nifty tick from Redis and sets opening price
2. _market_open() continues gracefully if Redis fetch fails
3. _market_open() skips MWCB when tick data has zero ltp
4. _market_open() skips MWCB when no tick data in Redis
5. tick_evaluation first-tick fallback sets opening price when Redis missed it
6. tick_evaluation skips fallback for BANKNIFTY ticks
7. tick_evaluation skips fallback when opening price already set
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import orjson
import pytest

from src.lifecycle.daily_orchestrator import DailyOrchestrator
from src.services.mwcb_monitor import MWCBMonitor

# ── Helpers ───────────────────────────────────────────────────────────


def _make_engine_mock(*, mwcb_monitor: MWCBMonitor | MagicMock | None = None) -> MagicMock:
    """Minimal engine mock for _market_open() tests."""
    engine = MagicMock()

    engine._strategies = {"s1": MagicMock()}
    engine._strategy_states = {}
    engine.active_strategy_count = 1
    engine.kill_switch = MagicMock()
    engine.kill_switch.heartbeat = MagicMock()

    # MWCB monitor
    engine._mwcb_monitor = mwcb_monitor

    # Redis manager — default returns empty tick
    redis_conn = AsyncMock()
    redis_conn.get = AsyncMock(return_value=None)
    engine._redis_manager = MagicMock()
    engine._redis_manager.get = AsyncMock(return_value=redis_conn)

    # Rectifier (for intraday sync task)
    engine._rectifier = MagicMock()
    engine._rectifier.run_all_strategies = AsyncMock(return_value={})

    return engine


# ── Orchestrator _market_open() Tests ─────────────────────────────────


class TestMarketOpenMWCB:
    """MWCB opening price wiring in daily_orchestrator._market_open()."""

    @pytest.mark.asyncio
    async def test_sets_mwcb_from_redis_tick(self) -> None:
        """_market_open() reads Nifty tick from Redis and sets opening price."""
        mock_mwcb = MagicMock(spec=MWCBMonitor)
        engine = _make_engine_mock(mwcb_monitor=mock_mwcb)

        # Redis DB 1 returns a valid Nifty tick
        redis_conn = AsyncMock()
        redis_conn.get = AsyncMock(
            return_value=orjson.dumps({"ltp": 22150.50, "symbol": "NSE:NIFTY50-INDEX"}),
        )
        engine._redis_manager.get = AsyncMock(return_value=redis_conn)

        orch = DailyOrchestrator(engine)
        await orch._market_open()

        # Verify Redis DB 1 was queried
        engine._redis_manager.get.assert_any_call(1)
        redis_conn.get.assert_called_once_with("ticks:NSE:NIFTY50-INDEX")

        # Verify opening price was set
        mock_mwcb.set_opening_price.assert_called_once_with(22150.50)

    @pytest.mark.asyncio
    async def test_redis_failure_is_non_fatal(self) -> None:
        """_market_open() continues gracefully if Redis fetch fails."""
        mock_mwcb = MagicMock(spec=MWCBMonitor)
        engine = _make_engine_mock(mwcb_monitor=mock_mwcb)

        # Redis raises an error
        engine._redis_manager.get = AsyncMock(side_effect=ConnectionError("Redis down"))

        orch = DailyOrchestrator(engine)

        # Should not raise
        await orch._market_open()

        # MWCB not set (Redis failed)
        mock_mwcb.set_opening_price.assert_not_called()

        # But strategies were still activated (step 1 ran fine)
        from src.models import StrategyState
        assert engine._strategy_states["s1"] == StrategyState.ACTIVE

    @pytest.mark.asyncio
    async def test_skips_when_no_tick_data(self) -> None:
        """_market_open() skips MWCB when no tick data in Redis (returns None)."""
        mock_mwcb = MagicMock(spec=MWCBMonitor)
        engine = _make_engine_mock(mwcb_monitor=mock_mwcb)

        # Redis returns None (no Nifty ticks yet)
        redis_conn = AsyncMock()
        redis_conn.get = AsyncMock(return_value=None)
        engine._redis_manager.get = AsyncMock(return_value=redis_conn)

        orch = DailyOrchestrator(engine)
        await orch._market_open()

        mock_mwcb.set_opening_price.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_when_ltp_is_zero(self) -> None:
        """_market_open() skips MWCB when tick has ltp=0."""
        mock_mwcb = MagicMock(spec=MWCBMonitor)
        engine = _make_engine_mock(mwcb_monitor=mock_mwcb)

        redis_conn = AsyncMock()
        redis_conn.get = AsyncMock(
            return_value=orjson.dumps({"ltp": 0, "symbol": "NSE:NIFTY50-INDEX"}),
        )
        engine._redis_manager.get = AsyncMock(return_value=redis_conn)

        orch = DailyOrchestrator(engine)
        await orch._market_open()

        mock_mwcb.set_opening_price.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_when_mwcb_is_none(self) -> None:
        """_market_open() skips MWCB block entirely when monitor is None."""
        engine = _make_engine_mock(mwcb_monitor=None)

        orch = DailyOrchestrator(engine)

        # Should not raise
        await orch._market_open()

        # Redis DB 1 should NOT be queried (guard: mwcb_monitor is not None)
        for call in engine._redis_manager.get.call_args_list:
            assert call[0][0] != 1, "Should not query Redis DB 1 when MWCB is None"


# ── Tick Evaluation First-Tick Fallback Tests ─────────────────────────


class TestFirstTickFallback:
    """First NIFTY tick sets MWCB opening price when _market_open missed it."""

    @pytest.mark.asyncio
    async def test_first_nifty_tick_sets_opening_price(self) -> None:
        """First NIFTY tick sets MWCB opening price when not yet set."""
        from src.services.tick_evaluation import TickEvaluationService

        mock_mwcb = MagicMock(spec=MWCBMonitor)
        mock_mwcb._opening_price = None  # Not set yet
        mock_mwcb.on_tick = MagicMock(
            return_value=MagicMock(is_halted=False),
        )

        svc = TickEvaluationService.__new__(TickEvaluationService)
        svc._mwcb_monitor = mock_mwcb
        svc._shared_indicators = MagicMock()
        svc._shared_indicators.on_tick = MagicMock(return_value={})
        svc._indicator_cache = {}
        svc._regime_detector = MagicMock()
        svc._regime_detector.on_tick = MagicMock()
        svc._regime_detector.get_hurst = MagicMock(return_value=0.5)
        svc._regime_detector.get_regime_confidence = MagicMock(return_value=0.8)
        svc._regime_publisher = None
        svc._sector_rotation = None
        svc._correlation_monitor = MagicMock()
        svc._correlation_monitor.update = MagicMock()
        svc._drift_monitor = MagicMock()
        svc._drift_monitor.observe = MagicMock(return_value=1.0)
        svc._anomaly_detector = MagicMock()
        svc._anomaly_detector.check = MagicMock(return_value=1.0)
        svc._symbol_index = {}  # No strategies subscribed
        svc._strategies = {}
        svc._strategy_states = {}
        svc._position_managers = {}
        svc._trailing_stops = {}
        svc._exit_managers = {}
        svc._kill_switch = MagicMock()
        svc._realtime_monitor = MagicMock()
        svc._health_monitor = MagicMock()
        svc._signal_service = MagicMock()
        svc._redis_manager = None
        svc._redis_db = 2
        svc._last_pnl_publish = 0

        # Create a Nifty tick (not BANKNIFTY)
        tick = MagicMock()
        tick.symbol = "NSE:NIFTY50-INDEX"
        tick.price = 22000.0
        tick.volume = 1000
        tick.timestamp = 1709280000000  # epoch ms

        await svc._evaluate_tick(tick)

        # First tick should set opening price
        mock_mwcb.set_opening_price.assert_called_once_with(22000.0)

    @pytest.mark.asyncio
    async def test_skips_fallback_for_banknifty(self) -> None:
        """BANKNIFTY ticks should NOT trigger the MWCB fallback."""
        from src.services.tick_evaluation import TickEvaluationService

        mock_mwcb = MagicMock(spec=MWCBMonitor)
        mock_mwcb._opening_price = None

        svc = TickEvaluationService.__new__(TickEvaluationService)
        svc._mwcb_monitor = mock_mwcb
        svc._shared_indicators = MagicMock()
        svc._shared_indicators.on_tick = MagicMock(return_value={})
        svc._indicator_cache = {}
        svc._regime_detector = MagicMock()
        svc._regime_detector.on_tick = MagicMock()
        svc._regime_detector.get_hurst = MagicMock(return_value=0.5)
        svc._regime_detector.get_regime_confidence = MagicMock(return_value=0.8)
        svc._regime_publisher = None
        svc._sector_rotation = None
        svc._correlation_monitor = MagicMock()
        svc._correlation_monitor.update = MagicMock()
        svc._drift_monitor = MagicMock()
        svc._drift_monitor.observe = MagicMock(return_value=1.0)
        svc._anomaly_detector = MagicMock()
        svc._anomaly_detector.check = MagicMock(return_value=1.0)
        svc._symbol_index = {}
        svc._strategies = {}
        svc._strategy_states = {}
        svc._position_managers = {}
        svc._trailing_stops = {}
        svc._exit_managers = {}
        svc._kill_switch = MagicMock()
        svc._realtime_monitor = MagicMock()
        svc._health_monitor = MagicMock()
        svc._signal_service = MagicMock()
        svc._redis_manager = None
        svc._redis_db = 2
        svc._last_pnl_publish = 0

        tick = MagicMock()
        tick.symbol = "NSE:BANKNIFTY-INDEX"
        tick.price = 48000.0
        tick.volume = 500
        tick.timestamp = 1709280000000

        await svc._evaluate_tick(tick)

        # BANKNIFTY should NOT set opening price
        mock_mwcb.set_opening_price.assert_not_called()

    @pytest.mark.asyncio
    async def test_skips_fallback_when_already_set(self) -> None:
        """No fallback if opening price is already set (from _market_open)."""
        from src.services.tick_evaluation import TickEvaluationService

        mock_mwcb = MagicMock(spec=MWCBMonitor)
        mock_mwcb._opening_price = 22000.0  # Already set
        mock_mwcb.on_tick = MagicMock(
            return_value=MagicMock(is_halted=False),
        )

        svc = TickEvaluationService.__new__(TickEvaluationService)
        svc._mwcb_monitor = mock_mwcb
        svc._shared_indicators = MagicMock()
        svc._shared_indicators.on_tick = MagicMock(return_value={})
        svc._indicator_cache = {}
        svc._regime_detector = MagicMock()
        svc._regime_detector.on_tick = MagicMock()
        svc._regime_detector.get_hurst = MagicMock(return_value=0.5)
        svc._regime_detector.get_regime_confidence = MagicMock(return_value=0.8)
        svc._regime_publisher = None
        svc._sector_rotation = None
        svc._correlation_monitor = MagicMock()
        svc._correlation_monitor.update = MagicMock()
        svc._drift_monitor = MagicMock()
        svc._drift_monitor.observe = MagicMock(return_value=1.0)
        svc._anomaly_detector = MagicMock()
        svc._anomaly_detector.check = MagicMock(return_value=1.0)
        svc._symbol_index = {}
        svc._strategies = {}
        svc._strategy_states = {}
        svc._position_managers = {}
        svc._trailing_stops = {}
        svc._exit_managers = {}
        svc._kill_switch = MagicMock()
        svc._realtime_monitor = MagicMock()
        svc._health_monitor = MagicMock()
        svc._signal_service = MagicMock()
        svc._redis_manager = None
        svc._redis_db = 2
        svc._last_pnl_publish = 0

        tick = MagicMock()
        tick.symbol = "NSE:NIFTY50-INDEX"
        tick.price = 22100.0
        tick.volume = 1000
        tick.timestamp = 1709280000000

        await svc._evaluate_tick(tick)

        # Opening price already set — fallback should NOT fire
        mock_mwcb.set_opening_price.assert_not_called()

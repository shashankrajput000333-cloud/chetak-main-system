"""Tests for DailyOHLCProvider wiring into engine tick evaluation.

Covers:
1. TickEvaluationService injects _daily_ohlc per tick from provider
2. No crash when daily_ohlc_provider is None
3. Unknown symbol gets None from provider
4. Pre-market phase calls provider.load()
5. Overnight phase calls provider.reset()
6. Graceful degradation when provider.load() raises
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.data.daily_ohlc_provider import DailyCandle, DailyOHLCProvider
from src.models import StrategyState
from src.services.tick_evaluation import TickEvaluationService

# ── Helpers ───────────────────────────────────────────────────────────


def _make_tick(symbol: str = "NSE:RELIANCE", price: float = 2500.0) -> MagicMock:
    tick = MagicMock()
    tick.symbol = symbol
    tick.price = price
    tick.volume = 100
    tick.timestamp = 1709280000000
    return tick


def _make_strategy(sid: str = "s1") -> MagicMock:
    strategy = MagicMock()
    strategy.on_tick = MagicMock(return_value=None)
    strategy.adjust_for_regime = MagicMock()
    strategy._indicator_state = None
    strategy._current_regime = None
    strategy._current_sector_phase = None
    strategy._daily_ohlc = None
    return strategy


def _make_tick_eval_svc(
    *,
    daily_ohlc_provider=None,
    strategies=None,
    symbol_index=None,
) -> TickEvaluationService:
    """Create a TickEvaluationService with minimal mocks."""
    strats = strategies or {}
    # Each strategy needs a position manager to avoid UnboundLocalError on pending_exits
    pm_map = {}
    for sid in strats:
        pm = MagicMock()
        pm.open_positions = []
        pm_map[sid] = pm
    svc = TickEvaluationService(
        strategies=strats,
        strategy_states={sid: StrategyState.ACTIVE for sid in strats},
        symbol_index=symbol_index or {},
        position_managers=pm_map,
        trailing_stops={},
        exit_managers={},
        shared_indicators=MagicMock(on_tick=MagicMock(return_value={})),
        indicator_cache={},
        kill_switch=MagicMock(is_strategy_halted=MagicMock(return_value=False)),
        realtime_monitor=MagicMock(check_strategy=MagicMock(return_value=True)),
        health_monitor=MagicMock(),
        drift_monitor=MagicMock(observe=MagicMock(return_value=1.0)),
        anomaly_detector=MagicMock(check=MagicMock(return_value=1.0)),
        regime_detector=MagicMock(
            on_tick=MagicMock(),
            get_hurst=MagicMock(return_value=0.5),
            get_regime_confidence=MagicMock(return_value=0.8),
        ),
        correlation_monitor=MagicMock(update=MagicMock()),
        signal_service=MagicMock(),
        redis_manager=None,
        redis_db=2,
        sector_rotation=None,
        regime_publisher=None,
        mwcb_monitor=None,
        daily_ohlc_provider=daily_ohlc_provider,
    )
    return svc


# ── TickEvaluationService Tests ───────────────────────────────────────


class TestTickEvalDailyOHLC:
    """DailyOHLCProvider injection in tick evaluation per-strategy loop."""

    @pytest.mark.asyncio
    async def test_tick_eval_injects_daily_ohlc(self) -> None:
        """Provider data is set on strategy._daily_ohlc each tick."""
        candle = DailyCandle(
            symbol="NSE:RELIANCE", date="2026-03-07",
            open=2480.0, high=2520.0, low=2470.0, close=2510.0, volume=5_000_000,
        )
        provider = MagicMock(spec=DailyOHLCProvider)
        provider.get = MagicMock(return_value=candle)

        strategy = _make_strategy()
        svc = _make_tick_eval_svc(
            daily_ohlc_provider=provider,
            strategies={"s1": strategy},
            symbol_index={"NSE:RELIANCE": ["s1"]},
        )

        tick = _make_tick("NSE:RELIANCE")
        await svc._evaluate_tick(tick)

        provider.get.assert_called_with("NSE:RELIANCE")
        assert strategy._daily_ohlc is candle

    @pytest.mark.asyncio
    async def test_tick_eval_no_provider_skips(self) -> None:
        """When daily_ohlc_provider=None, no crash and _daily_ohlc unchanged."""
        strategy = _make_strategy()
        strategy._daily_ohlc = "sentinel"  # should NOT be overwritten
        svc = _make_tick_eval_svc(
            daily_ohlc_provider=None,
            strategies={"s1": strategy},
            symbol_index={"NSE:RELIANCE": ["s1"]},
        )

        tick = _make_tick("NSE:RELIANCE")
        await svc._evaluate_tick(tick)

        # _daily_ohlc untouched (provider is None, injection skipped)
        assert strategy._daily_ohlc == "sentinel"

    @pytest.mark.asyncio
    async def test_tick_eval_unknown_symbol_gets_none(self) -> None:
        """Provider returns None for symbols without previous-day data."""
        provider = MagicMock(spec=DailyOHLCProvider)
        provider.get = MagicMock(return_value=None)

        strategy = _make_strategy()
        svc = _make_tick_eval_svc(
            daily_ohlc_provider=provider,
            strategies={"s1": strategy},
            symbol_index={"NSE:UNKNOWN": ["s1"]},
        )

        tick = _make_tick("NSE:UNKNOWN")
        await svc._evaluate_tick(tick)

        assert strategy._daily_ohlc is None


# ── Orchestrator Tests ────────────────────────────────────────────────


class TestOrchestratorDailyOHLC:
    """DailyOHLCProvider lifecycle in daily_orchestrator phases."""

    @pytest.mark.asyncio
    async def test_pre_market_loads_daily_ohlc(self) -> None:
        """_pre_market() calls provider.load() with strategy symbols."""
        from src.lifecycle.daily_orchestrator import DailyOrchestrator

        provider = MagicMock(spec=DailyOHLCProvider)
        provider.load = AsyncMock()
        provider.reset = MagicMock()

        engine = MagicMock()
        engine._daily_ohlc_provider = provider
        engine._strategy_configs = {}
        engine._strategies = {}
        engine.active_strategy_count = 0
        engine.kill_switch = MagicMock(is_engine_halted=MagicMock(return_value=False))
        engine.portfolio = MagicMock()
        engine.health_monitor = MagicMock()
        engine.performance_tracker = MagicMock()
        engine._eod_handler = MagicMock()
        engine._drift_monitor = MagicMock()
        engine._anomaly_detector = MagicMock()
        engine._regime_detector = MagicMock()
        engine._correlation_monitor = MagicMock()
        engine._sector_rotation = MagicMock()
        engine._mwcb_monitor = MagicMock()
        engine._pre_trade = MagicMock()
        engine._pre_trade._dup_check = MagicMock()
        engine._pre_trade._dup_check._recent_keys = MagicMock()
        engine._indicator_cache = {}
        engine._redis_manager = MagicMock()
        engine._redis_manager.get = AsyncMock(return_value=AsyncMock())
        engine._config = MagicMock()
        engine._config.database_url = "postgresql://test:test@localhost/test"
        engine._config.redis_session_db = 2
        engine._identity_service = MagicMock()
        engine._identity_service._refreshers = []
        engine._fundamental_provider = MagicMock()
        engine._fundamental_provider.refresh = AsyncMock()
        engine._model_server = MagicMock()
        engine._model_server.restore_accuracy = AsyncMock()

        # Mock DatabaseReader to return configs with symbols
        mock_cfg = MagicMock()
        mock_cfg.strategy_id = "s1"
        mock_cfg.symbols = ["NSE:RELIANCE", "NSE:TCS"]

        mock_pool = MagicMock()

        with patch("src.lifecycle.daily_orchestrator.DatabaseReader") as MockDB, \
             patch("src.lifecycle.daily_orchestrator.InstrumentSyncer"):
            mock_reader = AsyncMock()
            mock_reader.connect = AsyncMock()
            mock_reader.close = AsyncMock()
            mock_reader.load_strategies = AsyncMock(return_value=[mock_cfg])
            mock_reader.load_risk_policies = AsyncMock(return_value=[])
            mock_reader._pool = mock_pool
            MockDB.return_value = mock_reader

            orch = DailyOrchestrator(engine)
            await orch._pre_market()

        # Verify provider was reset and loaded
        provider.reset.assert_called_once()
        provider.load.assert_called_once()
        call_args = provider.load.call_args
        assert call_args[0][0] is mock_pool
        assert set(call_args[0][1]) == {"NSE:RELIANCE", "NSE:TCS"}

    @pytest.mark.asyncio
    async def test_overnight_resets_daily_ohlc(self) -> None:
        """_overnight() calls provider.reset()."""
        from src.lifecycle.daily_orchestrator import DailyOrchestrator

        provider = MagicMock(spec=DailyOHLCProvider)
        provider.reset = MagicMock()

        engine = MagicMock()
        engine._daily_ohlc_provider = provider
        engine.performance_tracker = MagicMock()
        engine.performance_tracker.get_all_performances = MagicMock(return_value={})
        engine._shared_indicators = MagicMock()
        engine._kafka_producer = None

        orch = DailyOrchestrator(engine)
        await orch._overnight()

        provider.reset.assert_called_once()

    @pytest.mark.asyncio
    async def test_graceful_on_load_error(self) -> None:
        """Pre-market continues if provider.load() raises."""
        from src.lifecycle.daily_orchestrator import DailyOrchestrator

        provider = MagicMock(spec=DailyOHLCProvider)
        provider.load = AsyncMock(side_effect=RuntimeError("DB down"))
        provider.reset = MagicMock()

        engine = MagicMock()
        engine._daily_ohlc_provider = provider
        engine._strategy_configs = {}
        engine._strategies = {}
        engine.active_strategy_count = 0
        engine.kill_switch = MagicMock(is_engine_halted=MagicMock(return_value=False))
        engine.portfolio = MagicMock()
        engine.health_monitor = MagicMock()
        engine.performance_tracker = MagicMock()
        engine._eod_handler = MagicMock()
        engine._drift_monitor = MagicMock()
        engine._anomaly_detector = MagicMock()
        engine._regime_detector = MagicMock()
        engine._correlation_monitor = MagicMock()
        engine._sector_rotation = MagicMock()
        engine._mwcb_monitor = MagicMock()
        engine._pre_trade = MagicMock()
        engine._pre_trade._dup_check = MagicMock()
        engine._pre_trade._dup_check._recent_keys = MagicMock()
        engine._indicator_cache = {}
        engine._redis_manager = MagicMock()
        engine._redis_manager.get = AsyncMock(return_value=AsyncMock())
        engine._config = MagicMock()
        engine._config.database_url = "postgresql://test:test@localhost/test"
        engine._config.redis_session_db = 2
        engine._identity_service = MagicMock()
        engine._identity_service._refreshers = []
        engine._fundamental_provider = MagicMock()
        engine._fundamental_provider.refresh = AsyncMock()
        engine._model_server = MagicMock()
        engine._model_server.restore_accuracy = AsyncMock()

        mock_cfg = MagicMock()
        mock_cfg.strategy_id = "s1"
        mock_cfg.symbols = ["NSE:RELIANCE"]

        with patch("src.lifecycle.daily_orchestrator.DatabaseReader") as MockDB, \
             patch("src.lifecycle.daily_orchestrator.InstrumentSyncer"):
            mock_reader = AsyncMock()
            mock_reader.connect = AsyncMock()
            mock_reader.close = AsyncMock()
            mock_reader.load_strategies = AsyncMock(return_value=[mock_cfg])
            mock_reader.load_risk_policies = AsyncMock(return_value=[])
            mock_reader._pool = MagicMock()
            MockDB.return_value = mock_reader

            orch = DailyOrchestrator(engine)
            # Should NOT raise despite provider.load() error
            await orch._pre_market()

        # Provider.load was called (even though it failed)
        provider.load.assert_called_once()

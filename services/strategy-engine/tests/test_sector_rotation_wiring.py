"""Tests for sector rotation output wiring in tick evaluation.

Verifies that:
- SectorRotationDetector.on_tick() return value is stored in _sector_phases
- strategy._current_sector_phase is set from _sector_phases
- publish_sector is called on phase change (not on same phase)
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.services.tick_evaluation import TickEvaluationService


def _make_tick(symbol: str = "NIFTY BANK", price: float = 100.0) -> MagicMock:
    tick = MagicMock()
    tick.symbol = symbol
    tick.price = price
    tick.volume = 1000
    tick.timestamp = 1_700_000_000_000
    return tick


def _build_service(
    *,
    sector_rotation: MagicMock | None = None,
    regime_publisher: MagicMock | None = None,
) -> TickEvaluationService:
    """Build a TickEvaluationService with minimal mocks."""
    regime_detector = MagicMock()
    from chetak_strategies.regime import MarketRegime

    regime_detector.on_tick.return_value = MarketRegime.LOW_VOL_RANGE
    regime_detector.get_hurst.return_value = 0.5
    regime_detector.get_regime_confidence.return_value = 0.8

    shared_indicators = MagicMock()
    shared_indicators.on_tick.return_value = {"rsi_14": 50.0}

    correlation_monitor = MagicMock()
    kill_switch = MagicMock()
    kill_switch.is_strategy_halted.return_value = False

    realtime_monitor = MagicMock()
    realtime_monitor.check_portfolio.return_value = True
    realtime_monitor.check_strategy.return_value = True

    health_monitor = MagicMock()
    drift_monitor = MagicMock()
    drift_monitor.observe.return_value = 1.0
    anomaly_detector = MagicMock()
    anomaly_detector.check.return_value = 1.0
    signal_service = MagicMock()
    signal_service.handle_signal = AsyncMock()

    return TickEvaluationService(
        strategies={},
        strategy_states={},
        symbol_index={},
        position_managers={},
        trailing_stops={},
        exit_managers={},
        shared_indicators=shared_indicators,
        indicator_cache={},
        kill_switch=kill_switch,
        realtime_monitor=realtime_monitor,
        health_monitor=health_monitor,
        drift_monitor=drift_monitor,
        anomaly_detector=anomaly_detector,
        regime_detector=regime_detector,
        correlation_monitor=correlation_monitor,
        signal_service=signal_service,
        sector_rotation=sector_rotation,
        regime_publisher=regime_publisher,
    )


class TestSectorRotationPhaseStorage:
    """Verify on_tick return value is stored in _sector_phases."""

    @pytest.mark.asyncio
    async def test_phase_stored_in_sector_phases(self) -> None:
        from chetak_strategies.regime.sector_rotation import SectorPhase

        sector_rotation = MagicMock()
        sector_rotation.on_tick.return_value = SectorPhase.LEADING

        svc = _build_service(sector_rotation=sector_rotation)
        tick = _make_tick("NIFTY BANK", 48000.0)

        await svc._evaluate_tick(tick)

        assert svc._sector_phases["NIFTY BANK"] == "leading"

    @pytest.mark.asyncio
    async def test_none_phase_not_stored(self) -> None:
        sector_rotation = MagicMock()
        sector_rotation.on_tick.return_value = None

        svc = _build_service(sector_rotation=sector_rotation)
        tick = _make_tick("NIFTY 50", 22500.0)

        await svc._evaluate_tick(tick)

        assert "NIFTY 50" not in svc._sector_phases

    @pytest.mark.asyncio
    async def test_phase_updates_on_change(self) -> None:
        from chetak_strategies.regime.sector_rotation import SectorPhase

        sector_rotation = MagicMock()
        svc = _build_service(sector_rotation=sector_rotation)

        # First tick: LEADING
        sector_rotation.on_tick.return_value = SectorPhase.LEADING
        await svc._evaluate_tick(_make_tick("NIFTY BANK", 48000.0))
        assert svc._sector_phases["NIFTY BANK"] == "leading"

        # Second tick: WEAKENING
        sector_rotation.on_tick.return_value = SectorPhase.WEAKENING
        await svc._evaluate_tick(_make_tick("NIFTY BANK", 47000.0))
        assert svc._sector_phases["NIFTY BANK"] == "weakening"


class TestSectorPhaseInjectedIntoStrategy:
    """Verify strategy._current_sector_phase is set."""

    @pytest.mark.asyncio
    async def test_strategy_gets_sector_phase(self) -> None:
        from chetak_strategies.regime.sector_rotation import SectorPhase

        from src.models import StrategyState

        sector_rotation = MagicMock()
        sector_rotation.on_tick.return_value = SectorPhase.IMPROVING

        strategy = MagicMock()
        strategy.on_tick.return_value = None
        strategy.adjust_for_regime = MagicMock()

        svc = _build_service(sector_rotation=sector_rotation)
        svc._strategies["s1"] = strategy
        svc._strategy_states["s1"] = StrategyState.ACTIVE
        svc._symbol_index["NIFTY BANK"] = ["s1"]
        svc._position_managers["s1"] = MagicMock()

        await svc._evaluate_tick(_make_tick("NIFTY BANK", 48000.0))

        assert strategy._current_sector_phase == "improving"

    @pytest.mark.asyncio
    async def test_strategy_gets_none_when_no_phase(self) -> None:
        from src.models import StrategyState

        sector_rotation = MagicMock()
        sector_rotation.on_tick.return_value = None

        strategy = MagicMock()
        strategy.on_tick.return_value = None
        strategy.adjust_for_regime = MagicMock()

        svc = _build_service(sector_rotation=sector_rotation)
        svc._strategies["s1"] = strategy
        svc._strategy_states["s1"] = StrategyState.ACTIVE
        svc._symbol_index["SYM"] = ["s1"]
        svc._position_managers["s1"] = MagicMock()

        await svc._evaluate_tick(_make_tick("SYM", 100.0))

        assert strategy._current_sector_phase is None


class TestSectorPhasePublish:
    """Verify publish_sector is called on phase change."""

    @pytest.mark.asyncio
    async def test_publish_called_on_phase_change(self) -> None:
        from chetak_strategies.regime.sector_rotation import SectorPhase

        sector_rotation = MagicMock()
        regime_publisher = MagicMock()
        regime_publisher.publish_regime = AsyncMock()
        regime_publisher.publish_sector = AsyncMock()

        svc = _build_service(
            sector_rotation=sector_rotation,
            regime_publisher=regime_publisher,
        )

        # First tick — new phase, should publish
        sector_rotation.on_tick.return_value = SectorPhase.LEADING
        await svc._evaluate_tick(_make_tick("NIFTY BANK", 48000.0))

        regime_publisher.publish_sector.assert_awaited_once_with(
            "NIFTY BANK", "leading",
        )

    @pytest.mark.asyncio
    async def test_publish_not_called_on_same_phase(self) -> None:
        from chetak_strategies.regime.sector_rotation import SectorPhase

        sector_rotation = MagicMock()
        regime_publisher = MagicMock()
        regime_publisher.publish_regime = AsyncMock()
        regime_publisher.publish_sector = AsyncMock()

        svc = _build_service(
            sector_rotation=sector_rotation,
            regime_publisher=regime_publisher,
        )

        # Two ticks with same phase
        sector_rotation.on_tick.return_value = SectorPhase.LEADING
        await svc._evaluate_tick(_make_tick("NIFTY BANK", 48000.0))
        await svc._evaluate_tick(_make_tick("NIFTY BANK", 48100.0))

        # Only called once (first tick), not on second (same phase)
        assert regime_publisher.publish_sector.await_count == 1

    @pytest.mark.asyncio
    async def test_publish_error_does_not_crash(self) -> None:
        from chetak_strategies.regime.sector_rotation import SectorPhase

        sector_rotation = MagicMock()
        sector_rotation.on_tick.return_value = SectorPhase.LAGGING

        regime_publisher = MagicMock()
        regime_publisher.publish_regime = AsyncMock()
        regime_publisher.publish_sector = AsyncMock(side_effect=RuntimeError("Redis down"))

        svc = _build_service(
            sector_rotation=sector_rotation,
            regime_publisher=regime_publisher,
        )

        # Should not raise
        await svc._evaluate_tick(_make_tick("NIFTY BANK", 48000.0))

        # Phase still stored despite publish failure
        assert svc._sector_phases["NIFTY BANK"] == "lagging"

    @pytest.mark.asyncio
    async def test_no_publish_when_publisher_is_none(self) -> None:
        from chetak_strategies.regime.sector_rotation import SectorPhase

        sector_rotation = MagicMock()
        sector_rotation.on_tick.return_value = SectorPhase.IMPROVING

        svc = _build_service(
            sector_rotation=sector_rotation,
            regime_publisher=None,
        )

        # Should not raise
        await svc._evaluate_tick(_make_tick("NIFTY BANK", 48000.0))

        # Phase still stored
        assert svc._sector_phases["NIFTY BANK"] == "improving"

"""Tests for full regime penalty in SignalService."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from chetak_models.enums import OrderSide, OrderType, SignalType
from chetak_strategies.regime import MarketRegime

from src.analytics.performance_tracker import PerformanceTracker
from src.models import OrderRequest
from src.services.signal_service import SignalService


def _make_signal(symbol="NSE:RELIANCE-EQ", strategy_id="strat_1"):
    from chetak_strategies.base import Signal
    return Signal(
        strategy_id=strategy_id,
        symbol=symbol,
        signal_type=SignalType.BUY,
        price=2500.0,
        confidence=0.8,
    )


def _make_strategy(regime_affinity=None):
    strategy = MagicMock()
    strategy.on_signal.return_value = OrderRequest(
        strategy_id="strat_1", symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY, quantity=0, price=2500.0,
        order_type=OrderType.MARKET,
    )
    if regime_affinity:
        strategy.regime_affinity = regime_affinity
    else:
        strategy.regime_affinity = {r: 0.5 for r in MarketRegime}
    return strategy


def _make_service(strategy=None, regime=MarketRegime.LOW_VOL_RANGE, perf_tracker=None):
    if strategy is None:
        strategy = _make_strategy()
    if perf_tracker is None:
        perf_tracker = PerformanceTracker()

    regime_detector = MagicMock()
    regime_detector.get_regime.return_value = regime

    pm = MagicMock()
    pm.open_positions = []
    pm.total_unrealized_pnl = 0.0

    svc = SignalService(
        strategies={"strat_1": strategy},
        strategy_configs={"strat_1": MagicMock(algo_id="ALGO_001", max_position_size=100)},
        position_managers={"strat_1": pm},
        portfolio=MagicMock(snapshot=MagicMock(return_value=MagicMock(
            total_realized_pnl=0, peak_pnl=100000,
        ))),
        pre_trade=MagicMock(validate=MagicMock(return_value=MagicMock(approved=True))),
        performance_tracker=perf_tracker,
        adaptive_sizer=MagicMock(compute=MagicMock(return_value=10)),
        regime_detector=regime_detector,
        correlation_monitor=MagicMock(get_penalty=MagicMock(return_value=1.0)),
        trade_journal=MagicMock(),
        indicator_cache={"NSE:RELIANCE-EQ": {"atr_14": 20.0}},
    )
    svc.set_order_publisher(AsyncMock(publish_order=AsyncMock(return_value=True)))
    svc.set_ml_publisher(None)
    return svc


@pytest.mark.asyncio
async def test_low_vol_range_applies_strategy_affinity():
    """LOW_VOL_RANGE uses strategy.regime_affinity instead of hardcoded 1.0."""
    strategy = _make_strategy(regime_affinity={
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    })
    svc = _make_service(strategy=strategy, regime=MarketRegime.LOW_VOL_RANGE)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    publisher = svc._order_publisher
    publisher.publish_order.assert_called_once()
    order = publisher.publish_order.call_args[0][0]
    assert order.quantity <= 2  # 10 * 0.15 = 1.5 -> max(1, int(1.5)) = 1


@pytest.mark.asyncio
async def test_trending_up_no_penalty_for_momentum():
    """TRENDING_UP with affinity=1.0 applies no regime penalty."""
    strategy = _make_strategy(regime_affinity={
        MarketRegime.LOW_VOL_RANGE: 0.15,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    })
    svc = _make_service(strategy=strategy, regime=MarketRegime.TRENDING_UP)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    publisher = svc._order_publisher
    publisher.publish_order.assert_called_once()
    order = publisher.publish_order.call_args[0][0]
    assert order.quantity == 10  # No reduction


@pytest.mark.asyncio
async def test_crisis_zero_affinity_reduces_to_floor():
    """CRISIS with affinity=0.0 reduces qty to floor (max(1, int(0)))=1."""
    strategy = _make_strategy(regime_affinity={r: 0.5 for r in MarketRegime})
    strategy.regime_affinity[MarketRegime.CRISIS] = 0.0
    svc = _make_service(strategy=strategy, regime=MarketRegime.CRISIS)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    # combined_penalty = 0.0, qty = max(1, int(10 * 0.0)) = 1 (floor)
    publisher = svc._order_publisher
    publisher.publish_order.assert_called_once()
    order = publisher.publish_order.call_args[0][0]
    assert order.quantity == 1


@pytest.mark.asyncio
async def test_adaptive_factor_tightens_on_low_win_rate():
    """Adaptive factor reduces penalty when regime win-rate < 0.3."""
    strategy = _make_strategy(regime_affinity={
        MarketRegime.LOW_VOL_RANGE: 0.5,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    })
    tracker = PerformanceTracker()
    for _ in range(10):
        tracker.record_regime_outcome("strat_1", MarketRegime.TRENDING_UP, win=False)

    svc = _make_service(strategy=strategy, regime=MarketRegime.TRENDING_UP, perf_tracker=tracker)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    # static=1.0, adaptive=max(0.1, 0.0)=0.1, regime_penalty=0.1
    # qty = max(1, int(10 * 0.1)) = 1
    publisher = svc._order_publisher
    publisher.publish_order.assert_called_once()
    order = publisher.publish_order.call_args[0][0]
    assert order.quantity <= 2


@pytest.mark.asyncio
async def test_no_adaptive_data_uses_static_only():
    """When no regime outcomes recorded, use static affinity only."""
    strategy = _make_strategy(regime_affinity={
        MarketRegime.LOW_VOL_RANGE: 0.5,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 1.0,
        MarketRegime.TRENDING_DOWN: 1.0,
        MarketRegime.CRISIS: 0.0,
    })
    svc = _make_service(strategy=strategy, regime=MarketRegime.TRENDING_UP)
    signal = _make_signal()

    await svc.handle_signal(signal, "strat_1")

    publisher = svc._order_publisher
    publisher.publish_order.assert_called_once()
    order = publisher.publish_order.call_args[0][0]
    assert order.quantity == 10  # 1.0 * 1.0 = 1.0, no reduction

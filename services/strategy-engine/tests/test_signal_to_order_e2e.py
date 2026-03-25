"""End-to-end: signal generation -> order construction -> publish.

Tests the SignalService pipeline: signal handling with kill switch gate,
ml_penalty rejection, and publish failure resilience.
"""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from chetak_models.enums import OrderSide, OrderType, SignalType
from chetak_models.order import OrderRequest
from chetak_strategies.base import Signal


def _make_signal(
    symbol: str = "NSE:RELIANCE-EQ",
    signal_type: SignalType = SignalType.BUY,
    confidence: float = 0.8,
    strategy_id: str = "momentum_1",
    price: float = 2500.0,
) -> Signal:
    return Signal(
        strategy_id=strategy_id,
        symbol=symbol,
        signal_type=signal_type,
        price=price,
        confidence=confidence,
    )


def _make_order_request(
    symbol: str = "NSE:RELIANCE-EQ",
    qty: int = 0,
    strategy_id: str = "momentum_1",
) -> OrderRequest:
    """Order with quantity=0 (adaptive sizer picks final qty)."""
    return OrderRequest(
        strategy_id=strategy_id,
        symbol=symbol,
        side=OrderSide.BUY,
        quantity=qty,
        price=Decimal("2500.00"),
        order_type=OrderType.MARKET,
        algo_id="LEGACY_MANUAL",
    )


def _make_signal_service():
    """Create a SignalService with mocked dependencies.

    Matches the real __init__ signature:
      strategies, strategy_configs, position_managers, portfolio,
      pre_trade, performance_tracker, adaptive_sizer, regime_detector,
      correlation_monitor, trade_journal, indicator_cache
    """
    from chetak_strategies.regime import MarketRegime

    from src.services.signal_service import SignalService

    # Mock strategy that returns an order on_signal
    mock_strategy = MagicMock()
    mock_strategy.on_signal = MagicMock(return_value=_make_order_request())
    mock_strategy.regime_affinity = {r: 1.0 for r in MarketRegime}

    # Mock position manager
    mock_pm = MagicMock()
    mock_pm.get_position = MagicMock(return_value=None)
    mock_pm.total_exposure = 0.0
    mock_pm.total_unrealized_pnl = 0.0
    mock_pm.open_positions = []

    # Mock portfolio
    mock_portfolio = MagicMock()
    snap = MagicMock()
    snap.total_realized_pnl = 0.0
    snap.peak_pnl = 100_000.0
    mock_portfolio.snapshot = MagicMock(return_value=snap)

    # Mock pre-trade validator -- approves all
    mock_pre_trade = MagicMock()
    mock_pre_trade.validate = MagicMock(
        return_value=MagicMock(approved=True, check_name="all_passed"),
    )

    # Mock performance tracker
    mock_perf = MagicMock()
    perf_stats = MagicMock(win_rate=0.55, avg_win=500.0, avg_loss=200.0)
    mock_perf._get_or_create = MagicMock(return_value=perf_stats)
    mock_perf.get_regime_win_rate = MagicMock(return_value=None)

    # Mock adaptive sizer -- returns reasonable qty
    mock_sizer = MagicMock()
    mock_sizer.compute = MagicMock(return_value=10)

    # Mock regime detector -- normal regime
    mock_regime = MagicMock()
    mock_regime.get_regime = MagicMock(return_value=MarketRegime.LOW_VOL_RANGE)

    # Mock correlation monitor
    mock_corr = MagicMock()
    mock_corr.get_penalty = MagicMock(return_value=1.0)

    # Mock trade journal
    mock_journal = MagicMock()
    mock_journal.record_signal = MagicMock()

    # Strategy config
    mock_config = MagicMock()
    mock_config.algo_id = "ALGO_001"
    mock_config.max_position_size = 100

    svc = SignalService(
        strategies={"momentum_1": mock_strategy},
        strategy_configs={"momentum_1": mock_config},
        position_managers={"momentum_1": mock_pm},
        portfolio=mock_portfolio,
        pre_trade=mock_pre_trade,
        performance_tracker=mock_perf,
        adaptive_sizer=mock_sizer,
        regime_detector=mock_regime,
        correlation_monitor=mock_corr,
        trade_journal=mock_journal,
        indicator_cache={"NSE:RELIANCE-EQ": {"atr_14": 45.0}},
    )

    # Wire mock publisher
    mock_publisher = AsyncMock()
    mock_publisher.publish_order = AsyncMock(return_value=True)
    svc.set_order_publisher(mock_publisher)

    return svc, mock_publisher


class TestSignalToOrderE2E:
    """Verify signal -> order pipeline end-to-end."""

    @pytest.mark.asyncio
    async def test_valid_signal_produces_order(self) -> None:
        """A valid signal with ml_penalty=1.0 generates and publishes an order."""
        svc, publisher = _make_signal_service()
        signal = _make_signal()

        await svc.handle_signal(signal, strategy_id="momentum_1", ml_penalty=1.0)

        # Order was published (adaptive sizer returned qty=10)
        publisher.publish_order.assert_awaited_once()
        published_order = publisher.publish_order.call_args[0][0]
        assert published_order.quantity == 10
        assert published_order.algo_id == "ALGO_001"

    @pytest.mark.asyncio
    async def test_low_ml_penalty_blocks_signal(self) -> None:
        """ml_penalty < 0.5 prevents signal from generating an order."""
        svc, publisher = _make_signal_service()
        signal = _make_signal()

        await svc.handle_signal(signal, strategy_id="momentum_1", ml_penalty=0.3)

        publisher.publish_order.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_publish_failure_does_not_crash(self) -> None:
        """Failed order publish is handled gracefully (no exception)."""
        svc, publisher = _make_signal_service()
        publisher.publish_order = AsyncMock(return_value=False)
        signal = _make_signal()

        # Should not raise -- publish failure increments SIGNALS_REJECTED counter
        await svc.handle_signal(signal, strategy_id="momentum_1", ml_penalty=1.0)

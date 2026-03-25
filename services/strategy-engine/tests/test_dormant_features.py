"""Tests for WP6 dormant feature activation — SignalAggregator wiring."""
from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch


def _make_engine_config(*, use_aggregator: bool = False):
    """Create a mock EngineConfig with all required attributes."""
    config = MagicMock()
    config.redis_url = "redis://localhost:6379/0"
    config.redis_ml_db = 4
    config.redis_session_db = 2
    config.indicator_timeframes = ["1m"]
    config.ml_inference_enabled = False
    config.paper_mode = True
    config.paper_slippage_bps = 5
    config.paper_capital = 20_000.0
    config.order_channel = "orders:new"
    config.fill_channel = "orders:fill"
    config.order_transport = "pubsub"
    config.kill_switch_heartbeat_timeout_sec = 60
    config.max_position_size = 1000
    config.max_order_value = 1000000
    config.max_price_deviation_pct = 5.0
    config.max_exposure = 5000000
    config.daily_loss_limit = 50000
    config.max_drawdown_pct = 10.0
    config.feed_grpc_host = "scout"
    config.feed_grpc_port = 50051
    config.anomaly_threshold = 0.0
    config.use_aggregator = use_aggregator
    config.alpha_pyramid_mode = "disabled"
    config.l1_alpha_threshold = 0.3
    return config


class TestSignalAggregatorEngineWiring:
    """Verify aggregator is passed to SignalService based on config."""

    def test_signal_aggregator_wired_when_enabled(self) -> None:
        """use_aggregator=True -> aggregator passed to SignalService."""
        from src.engine import StrategyExecutionEngine

        engine = StrategyExecutionEngine(_make_engine_config(use_aggregator=True))
        assert engine._signal_service._signal_aggregator is not None
        assert engine._signal_service._signal_aggregator is engine._signal_aggregator

    def test_signal_aggregator_not_wired_when_disabled(self) -> None:
        """Default (use_aggregator=False) -> aggregator is None in SignalService."""
        from src.engine import StrategyExecutionEngine

        engine = StrategyExecutionEngine(_make_engine_config(use_aggregator=False))
        assert engine._signal_service._signal_aggregator is None


class TestSignalAggregatorInHandleSignal:
    """Verify aggregator is called (or bypassed) during handle_signal."""

    @staticmethod
    def _build_service(*, aggregator=None):
        """Build a minimal SignalService with mocked deps."""
        from chetak_models.enums import OrderSide

        from src.models import OrderRequest, StrategyConfig
        from src.services.signal_service import SignalService

        strategy = MagicMock()
        strategy.on_signal.return_value = OrderRequest(
            symbol="NSE:RELIANCE", quantity=0, side=OrderSide.BUY,
            strategy_id="test-1", price=Decimal("1500"),
        )
        strategy.regime_affinity = {}

        sizer = MagicMock()
        sizer.compute.return_value = 5
        sizer.base_capital = 10_000.0

        position = MagicMock()
        position.current_qty = 0

        pm = MagicMock()
        pm.get_position.return_value = position
        pm.total_unrealized_pnl = 0.0
        pm.open_positions = []

        portfolio = MagicMock()
        snap = MagicMock()
        snap.total_realized_pnl = 0.0
        snap.peak_pnl = 0.0
        portfolio.snapshot.return_value = snap

        perf_tracker = MagicMock()
        perf = MagicMock()
        perf.win_rate = 0.5
        perf.avg_win = 100.0
        perf.avg_loss = 50.0
        perf_tracker._get_or_create.return_value = perf
        perf_tracker.get_regime_win_rate.return_value = None

        pre_trade = MagicMock()
        result_mock = MagicMock()
        result_mock.approved = True
        pre_trade.validate.return_value = result_mock

        regime_detector = MagicMock()
        regime_mock = MagicMock()
        regime_mock.value = "low_vol"
        regime_detector.get_regime.return_value = regime_mock

        corr_monitor = MagicMock()
        corr_monitor.get_penalty.return_value = 1.0

        journal = MagicMock()

        publisher = MagicMock()
        publisher.publish_order = AsyncMock(return_value=True)

        config = StrategyConfig(
            strategy_id="test-1", strategy_type="ema_crossover",
            name="Test", symbols=["NSE:RELIANCE"], params={},
            max_position_size=10,
        )

        service = SignalService(
            strategies={"test-1": strategy},
            strategy_configs={"test-1": config},
            position_managers={"test-1": pm},
            portfolio=portfolio,
            pre_trade=pre_trade,
            performance_tracker=perf_tracker,
            adaptive_sizer=sizer,
            regime_detector=regime_detector,
            correlation_monitor=corr_monitor,
            trade_journal=journal,
            indicator_cache={"NSE:RELIANCE": {"atr_14": 5.0}},
            signal_aggregator=aggregator,
        )
        service.set_order_publisher(publisher)
        return service

    @staticmethod
    def _make_signal():
        signal = MagicMock()
        signal.signal_type = MagicMock()
        signal.signal_type.value = "BUY"
        signal.symbol = "NSE:RELIANCE"
        signal.price = 1500.0
        signal.confidence = 0.8
        return signal

    def test_signal_aggregator_combine_called(self) -> None:
        """When aggregator is provided and ml_penalty < 1, combine_confidence is called."""
        aggregator = MagicMock()
        aggregator.combine_confidence.return_value = 0.75

        service = self._build_service(aggregator=aggregator)
        signal = self._make_signal()

        with patch("src.services.signal_service.SIGNALS_GENERATED"), \
             patch("src.services.signal_service.SIGNALS_REJECTED"):
            asyncio.run(service.handle_signal(signal, "test-1", ml_penalty=0.7))

        aggregator.combine_confidence.assert_called_once_with(
            rule_confidence=0.8,
            ml_confidence=0.7,
        )

    def test_signal_aggregator_bypass_when_none(self) -> None:
        """When aggregator is None, handle_signal uses default ml_penalty behavior."""
        service = self._build_service(aggregator=None)
        signal = self._make_signal()

        published_orders: list = []

        async def _capture(order):
            published_orders.append(order)
            return True

        service._order_publisher.publish_order = _capture

        with patch("src.services.signal_service.SIGNALS_GENERATED"), \
             patch("src.services.signal_service.SIGNALS_REJECTED"):
            asyncio.run(service.handle_signal(signal, "test-1", ml_penalty=0.9))

        # Order should still be published (ml_penalty >= 0.5)
        assert len(published_orders) == 1

    def test_aggregator_not_called_when_ml_penalty_is_one(self) -> None:
        """When ml_penalty is 1.0 (no ML prediction), aggregator is not called."""
        aggregator = MagicMock()
        aggregator.combine_confidence.return_value = 0.85

        service = self._build_service(aggregator=aggregator)
        signal = self._make_signal()

        with patch("src.services.signal_service.SIGNALS_GENERATED"), \
             patch("src.services.signal_service.SIGNALS_REJECTED"):
            asyncio.run(service.handle_signal(signal, "test-1", ml_penalty=1.0))

        # ml_penalty == 1.0 means "no ML penalty" -> aggregator not triggered
        aggregator.combine_confidence.assert_not_called()

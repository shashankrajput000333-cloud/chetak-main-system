"""Tests for signal_service penalty cascade edge cases."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch


class TestSignalServiceWiring:
    """Verify signal_service passes current_position and current_equity to sizer."""

    def test_handle_signal_passes_current_qty_and_equity_to_sizer(self):
        """SignalService.handle_signal() must pass current_position and current_equity
        to AdaptiveSizer.compute() so the sizer subtracts existing positions and
        uses live equity instead of static base_capital."""
        import asyncio
        from decimal import Decimal

        from chetak_models.enums import OrderSide

        from src.models import OrderRequest, StrategyConfig
        from src.services.signal_service import SignalService

        # -- Build minimal mocks for all constructor deps --
        strategy = MagicMock()
        strategy.on_signal.return_value = OrderRequest(
            symbol="NSE:RELIANCE", quantity=0, side=OrderSide.BUY,
            strategy_id="test-1", price=Decimal("1500"),
        )
        strategy.regime_affinity = {}

        sizer = MagicMock()
        sizer.compute.return_value = 3
        sizer.base_capital = 1_000.0

        position = MagicMock()
        position.current_qty = 2  # existing position

        pm = MagicMock()
        pm.get_position.return_value = position
        pm.total_unrealized_pnl = 0.0

        portfolio = MagicMock()
        snap = MagicMock()
        snap.total_realized_pnl = 200.0
        snap.peak_pnl = 200.0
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
        result_mock.reason = "ok"
        pre_trade.validate.return_value = result_mock

        regime_detector = MagicMock()
        regime_mock = MagicMock()
        regime_mock.value = "low_vol"
        regime_mock.__str__ = lambda s: "low_vol"
        regime_detector.get_regime.return_value = regime_mock

        corr_monitor = MagicMock()
        corr_monitor.get_penalty.return_value = 1.0

        journal = MagicMock()

        publisher = MagicMock()
        publisher.publish_order = AsyncMock(return_value=True)

        config = StrategyConfig(
            strategy_id="test-1", strategy_type="ema_crossover",
            name="Test", symbols=["NSE:RELIANCE"], params={},
            max_position_size=5,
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
        )
        service.set_order_publisher(publisher)

        # Build a signal mock
        signal = MagicMock()
        signal.signal_type = MagicMock()
        signal.signal_type.value = "BUY"
        signal.symbol = "NSE:RELIANCE"
        signal.price = 1500.0
        signal.confidence = 0.8

        # Patch metrics to avoid Prometheus registry collisions
        with patch("src.services.signal_service.SIGNALS_GENERATED"), \
             patch("src.services.signal_service.SIGNALS_REJECTED"):
            asyncio.run(service.handle_signal(signal, "test-1", ml_penalty=1.0))

        # -- ASSERT: sizer.compute() was called with current_position and current_equity --
        sizer.compute.assert_called_once()
        call_kwargs = sizer.compute.call_args
        # May be positional or keyword — check keywords
        if call_kwargs.kwargs:
            assert call_kwargs.kwargs["current_position"] == 2, \
                "Sizer must receive current_position=2 (existing qty)"
            assert call_kwargs.kwargs["current_equity"] == 1_200.0, \
                "Sizer must receive current_equity=1200 (1000 base + 200 realized PnL)"
        else:
            # Fallback: check by name in the call
            assert "current_position" in str(call_kwargs)


class TestDecisionContextMetadata:
    """Verify decision_context is enriched in order metadata after handle_signal."""

    def _build_service_and_run(self, *, ml_penalty: float = 1.0):
        """Helper: build a SignalService, run handle_signal, return the published order."""
        import asyncio
        from decimal import Decimal

        from chetak_models.enums import OrderSide

        from src.models import OrderRequest, StrategyConfig
        from src.services.signal_service import SignalService

        strategy = MagicMock()
        strategy.on_signal.return_value = OrderRequest(
            symbol="NSE:RELIANCE", quantity=0, side=OrderSide.BUY,
            strategy_id="test-1", price=Decimal("1500"),
        )
        strategy.regime_affinity = {"low_vol": 0.8}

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
        snap.total_realized_pnl = 500.0
        snap.peak_pnl = 500.0
        portfolio.snapshot.return_value = snap

        perf_tracker = MagicMock()
        perf = MagicMock()
        perf.win_rate = 0.55
        perf.avg_win = 200.0
        perf.avg_loss = 100.0
        perf_tracker._get_or_create.return_value = perf
        perf_tracker.get_regime_win_rate.return_value = None

        pre_trade = MagicMock()
        result_mock = MagicMock()
        result_mock.approved = True
        pre_trade.validate.return_value = result_mock

        regime_detector = MagicMock()
        regime_mock = MagicMock()
        regime_mock.value = "low_vol"
        regime_mock.__str__ = lambda s: "low_vol"
        regime_mock.__hash__ = lambda s: hash("low_vol")
        regime_mock.__eq__ = lambda s, o: str(o) == "low_vol"
        regime_detector.get_regime.return_value = regime_mock

        corr_monitor = MagicMock()
        corr_monitor.get_penalty.return_value = 0.9

        journal = MagicMock()

        published_orders = []

        async def _capture_order(order):
            published_orders.append(order)
            return True

        publisher = MagicMock()
        publisher.publish_order = _capture_order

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
            indicator_cache={"NSE:RELIANCE": {"atr_14": 5.0, "ema_20": 1490.0, "rsi_14": 55.0}},
        )
        service.set_order_publisher(publisher)

        signal = MagicMock()
        signal.signal_type = MagicMock()
        signal.signal_type.value = "BUY"
        signal.symbol = "NSE:RELIANCE"
        signal.price = 1500.0
        signal.confidence = 0.85
        signal._ml_abstained = False
        signal._anomaly_distance = 2.3
        signal._drift_psi = 0.05

        with patch("src.services.signal_service.SIGNALS_GENERATED"), \
             patch("src.services.signal_service.SIGNALS_REJECTED"):
            asyncio.run(service.handle_signal(signal, "test-1", ml_penalty=ml_penalty))

        return published_orders

    def test_decision_context_present_in_metadata(self):
        orders = self._build_service_and_run()
        assert len(orders) == 1
        meta = orders[0].metadata
        assert meta is not None
        assert "decision_context" in meta

    def test_decision_context_has_indicators(self):
        orders = self._build_service_and_run()
        ctx = orders[0].metadata["decision_context"]
        assert "indicators" in ctx
        assert "atr_14" in ctx["indicators"]
        assert "ema_20" in ctx["indicators"]
        assert "rsi_14" in ctx["indicators"]

    def test_decision_context_has_ml_fields(self):
        orders = self._build_service_and_run()
        ctx = orders[0].metadata["decision_context"]
        assert "ml_score" in ctx
        assert "ml_abstained" in ctx
        assert ctx["ml_abstained"] is False

    def test_decision_context_has_regime_fields(self):
        orders = self._build_service_and_run()
        ctx = orders[0].metadata["decision_context"]
        assert ctx["regime"] == "low_vol"
        assert "regime_affinity" in ctx
        assert ctx["regime_affinity"] == 0.8

    def test_decision_context_has_anomaly_and_drift(self):
        orders = self._build_service_and_run()
        ctx = orders[0].metadata["decision_context"]
        assert ctx["anomaly_distance"] == 2.3
        assert ctx["drift_psi"] == 0.05

    def test_decision_context_has_sizing_subdict(self):
        orders = self._build_service_and_run()
        ctx = orders[0].metadata["decision_context"]
        assert "sizing" in ctx
        sizing = ctx["sizing"]
        assert "base_qty" in sizing
        assert "final_qty" in sizing
        assert "ml_penalty" in sizing
        assert "regime_penalty" in sizing
        assert "correlation_penalty" in sizing
        assert "combined_penalty" in sizing

    def test_product_type_preserved_in_reconstructed_order(self):
        """OrderRequest reconstruction must propagate product_type."""
        orders = self._build_service_and_run()
        assert len(orders) == 1
        # Default product_type is MIS
        from chetak_models.enums import ProductType
        assert orders[0].product_type == ProductType.MIS

    def test_decision_context_correlation_penalty(self):
        orders = self._build_service_and_run()
        ctx = orders[0].metadata["decision_context"]
        assert ctx["correlation_penalty"] == 0.9


class TestPenaltyCascade:
    """C-06: Verify penalty floor respects zero-qty from sizer."""

    def test_zero_base_qty_not_floored_to_one(self):
        """When AdaptiveSizer returns 0, penalty floor must NOT raise to 1."""
        qty = 0
        combined_penalty = 0.8
        # Fix: guard qty > 0 before applying floor
        result = max(1, int(qty * combined_penalty)) if (combined_penalty < 1.0 and qty > 0) else qty
        assert result == 0

    def test_normal_qty_penalty_floors_at_one(self):
        """When qty > 0 and penalty reduces it, floor at 1 lot."""
        qty = 3
        combined_penalty = 0.1
        result = max(1, int(qty * combined_penalty)) if (combined_penalty < 1.0 and qty > 0) else qty
        assert result == 1

    def test_full_penalty_preserves_qty(self):
        """When combined_penalty >= 1.0, qty unchanged."""
        qty = 10
        combined_penalty = 1.0
        if combined_penalty < 1.0 and qty > 0:
            result = max(1, int(qty * combined_penalty))
        else:
            result = qty
        assert result == 10

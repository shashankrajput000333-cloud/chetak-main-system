"""Verify that strategy-engine uses types from chetak-models, chetak-strategies, chetak-risk-common.

All types in src.models and strategies.base must be the same object as the
respective chetak-* package exports. Uses `is` for identity checks.
"""

from __future__ import annotations


class TestSharedTypesFromModels:
    """Types re-exported via src.models."""

    def test_normalized_tick_is_from_chetak_models(self) -> None:
        from chetak_models.tick import NormalizedTick as SharedTick

        from src.models import NormalizedTick as LocalTick

        assert LocalTick is SharedTick

    def test_order_request_is_from_chetak_models(self) -> None:
        from chetak_models.order import OrderRequest as SharedOrderRequest

        from src.models import OrderRequest as LocalOrderRequest

        assert LocalOrderRequest is SharedOrderRequest

    def test_order_fill_is_from_chetak_models(self) -> None:
        from chetak_models.order import OrderFill as SharedOrderFill

        from src.models import OrderFill as LocalOrderFill

        assert LocalOrderFill is SharedOrderFill

    def test_signal_is_from_chetak_strategies(self) -> None:
        from chetak_strategies.base import Signal as SharedSignal

        from src.models import Signal as LocalSignal

        assert LocalSignal is SharedSignal

    def test_strategy_config_is_from_chetak_models(self) -> None:
        from chetak_models.strategy import StrategyConfig as SharedConfig

        from src.models import StrategyConfig as LocalConfig

        assert LocalConfig is SharedConfig

    def test_position_is_from_chetak_models(self) -> None:
        from chetak_models.position import Position as SharedPosition

        from src.models import Position as LocalPosition

        assert LocalPosition is SharedPosition

    def test_entry_is_from_chetak_models(self) -> None:
        from chetak_models.position import Entry as SharedEntry

        from src.models import Entry as LocalEntry

        assert LocalEntry is SharedEntry

    def test_risk_check_result_is_from_chetak_risk_common(self) -> None:
        from chetak_risk_common.result import RiskCheckResult as SharedResult

        from src.models import RiskCheckResult as LocalResult

        assert LocalResult is SharedResult

    def test_signal_type_is_from_chetak_models(self) -> None:
        from chetak_models.enums import SignalType as SharedSignalType

        from src.models import SignalType as LocalSignalType

        assert LocalSignalType is SharedSignalType

    def test_order_side_is_from_chetak_models(self) -> None:
        from chetak_models.enums import OrderSide as SharedOrderSide

        from src.models import OrderSide as LocalOrderSide

        assert LocalOrderSide is SharedOrderSide

    def test_order_type_is_from_chetak_models(self) -> None:
        from chetak_models.enums import OrderType as SharedOrderType

        from src.models import OrderType as LocalOrderType

        assert LocalOrderType is SharedOrderType

    def test_strategy_state_is_from_chetak_models(self) -> None:
        from chetak_models.strategy import StrategyState as SharedState

        from src.models import StrategyState as LocalState

        assert LocalState is SharedState


class TestBaseStrategyFromStrategiesBase:
    """BaseStrategy re-exported via src.strategies.base."""

    def test_base_strategy_is_from_chetak_strategies(self) -> None:
        from chetak_strategies.base import BaseStrategy as SharedBaseStrategy

        from src.strategies.base import BaseStrategy as LocalBaseStrategy

        assert LocalBaseStrategy is SharedBaseStrategy

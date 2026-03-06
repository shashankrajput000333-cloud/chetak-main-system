"""Tests for dormant component activation (Tasks 8-12)."""
from __future__ import annotations

from unittest.mock import MagicMock


def _make_engine_config():
    """Create a mock EngineConfig with all required attributes."""
    config = MagicMock()
    config.redis_url = "redis://localhost:6379/0"
    config.redis_ml_db = 4
    config.redis_session_db = 2
    config.indicator_timeframes = ["1m"]
    config.ml_inference_enabled = False
    config.paper_mode = True
    config.paper_slippage_bps = 5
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
    return config


def test_engine_has_strategy_scheduler():
    from src.engine import StrategyExecutionEngine

    engine = StrategyExecutionEngine(_make_engine_config())
    assert hasattr(engine, "_strategy_scheduler")


def test_engine_has_ab_tester():
    from src.engine import StrategyExecutionEngine

    engine = StrategyExecutionEngine(_make_engine_config())
    assert hasattr(engine, "_ab_tester")


def test_engine_has_signal_aggregator():
    from src.engine import StrategyExecutionEngine

    engine = StrategyExecutionEngine(_make_engine_config())
    assert hasattr(engine, "_signal_aggregator")


def test_engine_has_chartink_scanner():
    from src.engine import StrategyExecutionEngine

    engine = StrategyExecutionEngine(_make_engine_config())
    assert hasattr(engine, "_chartink_scanner")


def test_dep_registry_has_iv_surface():
    from src.engine import StrategyExecutionEngine

    engine = StrategyExecutionEngine(_make_engine_config())
    assert "iv_surface" in engine._dep_registry


def test_dep_registry_has_model_server():
    from src.engine import StrategyExecutionEngine

    engine = StrategyExecutionEngine(_make_engine_config())
    assert "model_server" in engine._dep_registry
    assert "fundamental_provider" in engine._dep_registry


def test_signal_pipeline_exports():
    from src.signal_pipeline import ConditionEvaluator, SignalAggregator

    assert ConditionEvaluator is not None
    assert SignalAggregator is not None

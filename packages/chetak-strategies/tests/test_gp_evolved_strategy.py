"""Tests for GP Evolved Strategy (chetak_strategies/builtin/gp_evolved.py).

Tests cover:
1. Mock compiled rule producing correct signal direction
2. Rule returns > 0 -> BUY signal
3. Rule returns <= 0 -> no signal
4. Missing compiled rule -> no signal
5. Cooldown respected
6. CRISIS regime -> disabled
7. Regime affinity values correct
8. on_start / on_stop lifecycle
9. Missing indicator -> no signal
10. Registration in strategy registry
"""
from __future__ import annotations

from unittest.mock import MagicMock

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.gp_evolved import (
    DEFAULT_GP_INDICATORS,
    GPEvolvedStrategy,
)
from chetak_strategies.regime import MarketRegime

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="gp_test_1",
        name="GP Test",
        strategy_type="gp_evolved",
        symbols=["NSE:RELIANCE-EQ"],
        params=params or {},
    )


def _tick(
    symbol: str = "NSE:RELIANCE-EQ",
    price: float = 2500.0,
    volume: int = 100_000,
    timestamp: int = 1_000_000,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=timestamp,
        price=price,
        volume=volume,
    )


def _make_full_indicators() -> dict[str, float]:
    """Return a complete indicator dict with all DEFAULT_GP_INDICATORS."""
    return {
        "rsi_14": 55.0,
        "macd": 0.5,
        "macd_signal": 0.3,
        "macd_histogram": 0.2,
        "atr_14": 25.0,
        "ema_9": 2490.0,
        "ema_21": 2480.0,
        "bb_upper": 2550.0,
        "bb_lower": 2450.0,
        "bb_middle": 2500.0,
        "adx_14": 30.0,
        "stoch_k": 65.0,
        "volume_ratio": 1.2,
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestGPEvolvedOnStart:
    def test_default_params(self) -> None:
        s = GPEvolvedStrategy()
        s.on_start(_config())
        assert s.config is not None
        assert s._confidence_threshold == 0.5
        assert s._min_interval_ms == 300_000
        assert s._compiled_rule is None  # no rule loaded

    def test_custom_params(self) -> None:
        s = GPEvolvedStrategy()
        s.on_start(_config({
            "confidence_threshold": 0.7,
            "min_signal_interval_ms": 60_000,
        }))
        assert s._confidence_threshold == 0.7
        assert s._min_interval_ms == 60_000


class TestGPEvolvedOnTick:
    def test_no_compiled_rule_returns_none(self) -> None:
        """Without a compiled rule, on_tick should return None."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._indicator_state = _make_full_indicators()
        assert s.on_tick(_tick()) is None

    def test_buy_signal_when_rule_positive(self) -> None:
        """When the compiled rule returns > 0, should emit BUY signal."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        # Mock a compiled rule that always returns positive
        s._compiled_rule = lambda *args: 2.5
        s._indicator_state = _make_full_indicators()

        signal = s.on_tick(_tick())
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 2500.0
        assert signal.strategy_id == "gp_test_1"
        assert signal.symbol == "NSE:RELIANCE-EQ"
        assert "gp_signal" in signal.metadata
        assert signal.metadata["gp_signal"] == 2.5

    def test_no_signal_when_rule_negative(self) -> None:
        """When the compiled rule returns <= 0, should return None."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: -1.0
        s._indicator_state = _make_full_indicators()

        assert s.on_tick(_tick()) is None

    def test_no_signal_when_rule_zero(self) -> None:
        """When the compiled rule returns exactly 0, should return None."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: 0.0
        s._indicator_state = _make_full_indicators()

        assert s.on_tick(_tick()) is None

    def test_no_signal_when_disabled(self) -> None:
        """When strategy is disabled (CRISIS), should return None."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: 5.0
        s._indicator_state = _make_full_indicators()
        s._disabled = True

        assert s.on_tick(_tick()) is None

    def test_missing_indicator_returns_none(self) -> None:
        """When a required indicator is missing, should return None."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: 2.0

        # Only partial indicators
        s._indicator_state = {"rsi_14": 55.0}
        assert s.on_tick(_tick()) is None

    def test_empty_indicators_returns_none(self) -> None:
        """When indicator state is empty, should return None."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: 2.0
        s._indicator_state = {}

        assert s.on_tick(_tick()) is None

    def test_rule_exception_returns_none(self) -> None:
        """When the compiled rule raises, should return None (not crash)."""
        s = GPEvolvedStrategy()
        s.on_start(_config())

        def bad_rule(*args: float) -> float:
            raise RuntimeError("rule crash")

        s._compiled_rule = bad_rule
        s._indicator_state = _make_full_indicators()

        assert s.on_tick(_tick()) is None

    def test_rule_returns_nan_returns_none(self) -> None:
        """When the rule returns NaN, should return None."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: float("nan")
        s._indicator_state = _make_full_indicators()

        assert s.on_tick(_tick()) is None

    def test_rule_returns_inf_returns_none(self) -> None:
        """When the rule returns inf, should return None."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: float("inf")
        s._indicator_state = _make_full_indicators()

        assert s.on_tick(_tick()) is None

    def test_cooldown_enforced(self) -> None:
        """Second signal within cooldown window should be suppressed."""
        s = GPEvolvedStrategy()
        s.on_start(_config({"min_signal_interval_ms": 300_000}))
        s._compiled_rule = lambda *args: 2.0
        s._indicator_state = _make_full_indicators()

        # First signal
        sig1 = s.on_tick(_tick(timestamp=1_000_000))
        assert sig1 is not None

        # Within cooldown (100ms later)
        sig2 = s.on_tick(_tick(timestamp=1_000_100))
        assert sig2 is None

        # After cooldown (400s later)
        sig3 = s.on_tick(_tick(timestamp=1_400_000))
        assert sig3 is not None

    def test_confidence_scaled_by_signal_magnitude(self) -> None:
        """Higher signal values should produce higher confidence."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._indicator_state = _make_full_indicators()

        # Small signal
        s._compiled_rule = lambda *args: 0.1
        sig_small = s.on_tick(_tick(timestamp=1_000_000))
        assert sig_small is not None

        # Large signal (different symbol to avoid cooldown)
        s._compiled_rule = lambda *args: 5.0
        sig_large = s.on_tick(_tick(symbol="NSE:TCS-EQ", timestamp=1_000_000))
        assert sig_large is not None

        assert sig_large.confidence >= sig_small.confidence

    def test_uses_indicator_state_over_engine(self) -> None:
        """_indicator_state should be used when available."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: 2.0
        mock_engine = MagicMock()
        s._indicator_engine = mock_engine
        s._indicator_state = _make_full_indicators()

        sig = s.on_tick(_tick())
        assert sig is not None
        # Engine should NOT be called when _indicator_state is available
        mock_engine.on_tick.assert_not_called()


class TestGPEvolvedRegime:
    def test_crisis_disables(self) -> None:
        """CRISIS regime should disable the strategy."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: 5.0
        s._indicator_state = _make_full_indicators()

        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True
        assert s.on_tick(_tick()) is None

    def test_trending_up_adjusts_threshold(self) -> None:
        """TRENDING_UP should lower confidence threshold."""
        s = GPEvolvedStrategy()
        s.on_start(_config({"confidence_threshold": 0.5}))
        s.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert s._disabled is False
        assert s._confidence_threshold == 0.4  # 0.5 - 0.1

    def test_low_vol_range_raises_threshold(self) -> None:
        """LOW_VOL_RANGE should raise confidence threshold."""
        s = GPEvolvedStrategy()
        s.on_start(_config({"confidence_threshold": 0.5}))
        s.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)
        assert s._disabled is False
        assert s._confidence_threshold == 0.65  # 0.5 + 0.15

    def test_regime_affinity_values(self) -> None:
        """Verify regime affinity dict matches spec."""
        assert GPEvolvedStrategy.regime_affinity == {
            MarketRegime.LOW_VOL_RANGE: 0.7,
            MarketRegime.HIGH_VOL_RANGE: 0.5,
            MarketRegime.TRENDING_UP: 0.8,
            MarketRegime.TRENDING_DOWN: 0.8,
            MarketRegime.CRISIS: 0.0,
        }

    def test_recovery_from_crisis(self) -> None:
        """After CRISIS, switching to TRENDING should re-enable."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: 2.0
        s._indicator_state = _make_full_indicators()

        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True

        s.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert s._disabled is False
        assert s.on_tick(_tick()) is not None


class TestGPEvolvedLifecycle:
    def test_on_stop_clears_state(self) -> None:
        """on_stop should clear compiled rule and signal history."""
        s = GPEvolvedStrategy()
        s.on_start(_config())
        s._compiled_rule = lambda *args: 1.0
        s._last_signal_at["NSE:RELIANCE-EQ"] = 1_000_000

        s.on_stop()
        assert s._compiled_rule is None
        assert len(s._last_signal_at) == 0

    def test_required_deps(self) -> None:
        """Strategy should declare model_server as required dependency."""
        assert GPEvolvedStrategy.required_deps == ("model_server",)

    def test_name_and_version(self) -> None:
        assert GPEvolvedStrategy.name == "gp_evolved"
        assert GPEvolvedStrategy.version == "1.0.0"

    def test_set_model_server(self) -> None:
        """set_model_server should inject the model server."""
        s = GPEvolvedStrategy()
        mock_server = MagicMock()
        s.set_model_server(mock_server)
        assert s._model_server is mock_server

    def test_model_server_load_rule_on_start(self) -> None:
        """on_start should try to load rule from model_server if no bytes in config."""
        s = GPEvolvedStrategy()
        mock_server = MagicMock()
        mock_server.get_gp_rule.return_value = None
        s.set_model_server(mock_server)

        s.on_start(_config())
        mock_server.get_gp_rule.assert_called_once_with("gp_test_1")


class TestGPEvolvedRegistry:
    def test_registered_in_strategy_registry(self) -> None:
        """gp_evolved should be registered in STRATEGY_REGISTRY."""
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("gp_evolved")
        assert cls is GPEvolvedStrategy

    def test_default_gp_indicators(self) -> None:
        """DEFAULT_GP_INDICATORS should contain standard indicator keys."""
        assert "rsi_14" in DEFAULT_GP_INDICATORS
        assert "macd" in DEFAULT_GP_INDICATORS
        assert "atr_14" in DEFAULT_GP_INDICATORS
        assert "ema_9" in DEFAULT_GP_INDICATORS
        assert "bb_upper" in DEFAULT_GP_INDICATORS
        assert "volume_ratio" in DEFAULT_GP_INDICATORS
        assert len(DEFAULT_GP_INDICATORS) == 13

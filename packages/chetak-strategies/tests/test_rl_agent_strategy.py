"""Tests for the RL Agent Strategy.

Validates model server integration, action-to-signal mapping, cooldown,
regime affinity, and graceful degradation.
"""
from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.rl_agent import RLAgentStrategy
from chetak_strategies.regime import MarketRegime

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _config(params: dict[str, Any] | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="rl_test_1",
        name="RL Agent Test",
        strategy_type="rl_agent",
        symbols=["NSE:RELIANCE"],
        params=params or {},
    )


def _tick(
    symbol: str = "NSE:RELIANCE",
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


def _indicators(
    rsi: float = 55.0,
    atr: float = 10.0,
    sma_20: float = 2495.0,
    sma_50: float = 2490.0,
    ema_9: float = 2500.0,
    vwap: float = 2498.0,
    volume_ratio: float = 1.2,
    sma_20_slope: float = 0.1,
    ema_9_slope: float = 0.15,
) -> dict[str, Any]:
    return {
        "rsi_14": rsi,
        "atr_14": atr,
        "sma_20": sma_20,
        "sma_50": sma_50,
        "ema_9": ema_9,
        "vwap": vwap,
        "volume_ratio": volume_ratio,
        "sma_20_slope_5": sma_20_slope,
        "ema_9_slope_5": ema_9_slope,
    }


def _mock_model_server(action: int = 0, confidence: float = 0.8) -> MagicMock:
    """Create a mock model server that returns a fixed action."""
    server = MagicMock()
    server.predict.return_value = (float(action), confidence)
    return server


# ---------------------------------------------------------------------------
# Test: Strategy registration
# ---------------------------------------------------------------------------


class TestRegistration:
    def test_strategy_name(self) -> None:
        s = RLAgentStrategy()
        assert s.name == "rl_agent"

    def test_strategy_version(self) -> None:
        s = RLAgentStrategy()
        assert s.version == "1.0.0"

    def test_required_deps(self) -> None:
        assert RLAgentStrategy.required_deps == ("model_server",)

    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import STRATEGY_REGISTRY

        assert "rl_agent" in STRATEGY_REGISTRY


# ---------------------------------------------------------------------------
# Test: Regime affinity
# ---------------------------------------------------------------------------


class TestRegimeAffinity:
    def test_regime_affinity_values(self) -> None:
        s = RLAgentStrategy()
        assert s.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 0.8
        assert s.regime_affinity[MarketRegime.HIGH_VOL_RANGE] == 0.8
        assert s.regime_affinity[MarketRegime.TRENDING_UP] == 0.8
        assert s.regime_affinity[MarketRegime.TRENDING_DOWN] == 0.8
        assert s.regime_affinity[MarketRegime.CRISIS] == 0.0

    def test_crisis_disables_strategy(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1))
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True

        # Should return None when disabled
        s._indicator_state = _indicators()
        result = s.on_tick(_tick())
        assert result is None

    def test_non_crisis_enables_strategy(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1))
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True

        s.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert s._disabled is False

    def test_high_vol_raises_confidence_threshold(self) -> None:
        s = RLAgentStrategy()
        s.on_start(_config({"confidence_threshold": 0.5}))
        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)
        assert s._confidence_threshold == 0.6  # 0.5 + 0.1


# ---------------------------------------------------------------------------
# Test: HOLD action (0)
# ---------------------------------------------------------------------------


class TestHoldAction:
    def test_hold_returns_none(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=0, confidence=0.9))
        s.on_start(_config())
        s._indicator_state = _indicators()
        result = s.on_tick(_tick())
        assert result is None


# ---------------------------------------------------------------------------
# Test: BUY action
# ---------------------------------------------------------------------------


class TestBuyAction:
    def test_buy_signal_generated(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1, confidence=0.8))
        s.on_start(_config())
        s._indicator_state = _indicators()

        result = s.on_tick(_tick(price=2500.0))

        assert result is not None
        assert result.signal_type == SignalType.BUY
        assert result.symbol == "NSE:RELIANCE"
        assert result.confidence == 0.8

    def test_buy_metadata_contains_sl(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=3, confidence=0.8))
        s.on_start(_config())
        s._indicator_state = _indicators(atr=10.0)

        result = s.on_tick(_tick(price=2500.0))

        assert result is not None
        assert result.metadata["rl_action"] == "BUY"
        assert result.metadata["rl_action_id"] == 3
        # Action 3: SL multiplier = 0.5 + (3-1)*0.5 = 1.5
        assert result.metadata["sl_multiplier"] == 1.5
        # SL price = 2500 - 1.5 * 10 = 2485
        assert result.metadata["sl_price"] == pytest.approx(2485.0)

    def test_buy_action_10_wide_sl(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=10, confidence=0.8))
        s.on_start(_config())
        s._indicator_state = _indicators(atr=10.0)

        result = s.on_tick(_tick(price=2500.0))

        assert result is not None
        # Action 10: SL multiplier = 0.5 + (10-1)*0.5 = 5.0
        assert result.metadata["sl_multiplier"] == 5.0


# ---------------------------------------------------------------------------
# Test: SELL action
# ---------------------------------------------------------------------------


class TestSellAction:
    def test_sell_signal_generated(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=11, confidence=0.8))
        s.on_start(_config())
        s._indicator_state = _indicators()

        result = s.on_tick(_tick())

        assert result is not None
        assert result.signal_type == SignalType.SELL

    def test_sell_metadata_contains_sl_above(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=11, confidence=0.8))
        s.on_start(_config())
        s._indicator_state = _indicators(atr=10.0)

        result = s.on_tick(_tick(price=2500.0))

        assert result is not None
        assert result.metadata["rl_action"] == "SELL"
        # Action 11: SL multiplier = 0.5
        assert result.metadata["sl_multiplier"] == 0.5
        # SL price = 2500 + 0.5 * 10 = 2505
        assert result.metadata["sl_price"] == pytest.approx(2505.0)


# ---------------------------------------------------------------------------
# Test: CLOSE action (21)
# ---------------------------------------------------------------------------


class TestCloseAction:
    def test_close_generates_sell_signal(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=21, confidence=0.8))
        s.on_start(_config())
        s._indicator_state = _indicators()

        result = s.on_tick(_tick())

        assert result is not None
        assert result.signal_type == SignalType.SELL
        assert result.metadata["rl_action"] == "CLOSE"
        assert result.metadata["rl_action_id"] == 21


# ---------------------------------------------------------------------------
# Test: Cooldown
# ---------------------------------------------------------------------------


class TestCooldown:
    def test_cooldown_respected(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1, confidence=0.8))
        s.on_start(_config())
        s._indicator_state = _indicators()

        # First signal at t=1_000_000
        result1 = s.on_tick(_tick(timestamp=1_000_000))
        assert result1 is not None

        # Second signal within 60s cooldown -> rejected
        s._indicator_state = _indicators()
        result2 = s.on_tick(_tick(timestamp=1_030_000))  # 30s later
        assert result2 is None

        # Third signal after cooldown -> accepted
        s._indicator_state = _indicators()
        result3 = s.on_tick(_tick(timestamp=1_061_000))  # 61s later
        assert result3 is not None

    def test_cooldown_per_symbol(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1, confidence=0.8))
        s.on_start(_config())

        # Signal for symbol A
        s._indicator_state = _indicators()
        r1 = s.on_tick(_tick(symbol="NSE:RELIANCE", timestamp=1_000_000))
        assert r1 is not None

        # Signal for symbol B at same time -> should work (different symbol)
        s._indicator_state = _indicators()
        r2 = s.on_tick(_tick(symbol="NSE:TCS", timestamp=1_000_000))
        assert r2 is not None


# ---------------------------------------------------------------------------
# Test: Missing model server (graceful)
# ---------------------------------------------------------------------------


class TestGracefulDegradation:
    def test_no_model_server_returns_none(self) -> None:
        s = RLAgentStrategy(model_server=None)
        s.on_start(_config())
        s._indicator_state = _indicators()

        result = s.on_tick(_tick())
        assert result is None

    def test_model_predict_exception_returns_none(self) -> None:
        server = MagicMock()
        server.predict.side_effect = RuntimeError("model not loaded")

        s = RLAgentStrategy(model_server=server)
        s.on_start(_config())
        s._indicator_state = _indicators()

        result = s.on_tick(_tick())
        assert result is None

    def test_missing_indicators_returns_none(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1))
        s.on_start(_config())
        # Indicators missing RSI
        s._indicator_state = {"atr_14": 10.0}
        result = s.on_tick(_tick())
        assert result is None

    def test_zero_atr_returns_none(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1))
        s.on_start(_config())
        s._indicator_state = _indicators(atr=0.0)
        result = s.on_tick(_tick())
        assert result is None


# ---------------------------------------------------------------------------
# Test: Confidence threshold
# ---------------------------------------------------------------------------


class TestConfidenceThreshold:
    def test_low_confidence_rejected(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1, confidence=0.3))
        s.on_start(_config({"confidence_threshold": 0.5}))
        s._indicator_state = _indicators()

        result = s.on_tick(_tick())
        assert result is None  # 0.3 < 0.5 threshold

    def test_high_confidence_accepted(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1, confidence=0.9))
        s.on_start(_config({"confidence_threshold": 0.5}))
        s._indicator_state = _indicators()

        result = s.on_tick(_tick())
        assert result is not None


# ---------------------------------------------------------------------------
# Test: on_stop cleanup
# ---------------------------------------------------------------------------


class TestOnStop:
    def test_on_stop_clears_state(self) -> None:
        s = RLAgentStrategy(model_server=_mock_model_server(action=1, confidence=0.8))
        s.on_start(_config())
        s._indicator_state = _indicators()
        s.on_tick(_tick())  # Sets _last_signal_at

        s.on_stop()

        assert s._model_server is None
        assert len(s._last_signal_at) == 0


# ---------------------------------------------------------------------------
# Test: Observation building
# ---------------------------------------------------------------------------


class TestObservationBuilding:
    def test_observation_has_8_features(self) -> None:
        s = RLAgentStrategy()
        tick = _tick(price=2500.0)
        obs = s._build_observation(tick, _indicators())
        assert obs is not None
        assert len(obs) == 8

    def test_rsi_normalized_to_0_1(self) -> None:
        s = RLAgentStrategy()
        obs = s._build_observation(_tick(), _indicators(rsi=70.0))
        assert obs is not None
        assert obs[0] == pytest.approx(0.7)  # 70 / 100

    def test_atr_ratio(self) -> None:
        s = RLAgentStrategy()
        obs = s._build_observation(
            _tick(price=2500.0),
            _indicators(atr=25.0),
        )
        assert obs is not None
        assert obs[1] == pytest.approx(25.0 / 2500.0)  # atr/price = 0.01

    def test_missing_optional_indicators_use_defaults(self) -> None:
        """Missing sma_50, vwap, slopes use 0.0 defaults."""
        s = RLAgentStrategy()
        partial = {
            "rsi_14": 50.0,
            "atr_14": 10.0,
            "sma_20": 2500.0,
            "ema_9": 2500.0,
        }
        obs = s._build_observation(_tick(price=2500.0), partial)
        assert obs is not None
        assert len(obs) == 8
        # Feature 5 (close - sma_50) / atr = 0.0 when sma_50 is None
        assert obs[5] == 0.0

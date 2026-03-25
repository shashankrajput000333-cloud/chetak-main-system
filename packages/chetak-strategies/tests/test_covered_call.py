"""Tests for CoveredCallStrategy."""

from __future__ import annotations

import time

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import OrderSide, SignalType

from chetak_strategies.options.covered_call import CoveredCallStrategy
from chetak_strategies.regime import MarketRegime


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_cc",
        name="Test Covered Call",
        strategy_type="covered_call",
        symbols=["NSE:NIFTY50"],
        params=params or {},
    )


def _tick(
    symbol: str = "NSE:NIFTY50",
    price: float = 22000.0,
    volume: int = 5000,
    timestamp: int = 1_000_000,
) -> NormalizedTick:
    return NormalizedTick(symbol=symbol, timestamp=timestamp, price=price, volume=volume)


class TestCoveredCallSignal:
    def test_entry_signal_generated(self) -> None:
        """Signal generated when ATR% elevated and RSI neutral."""
        s = CoveredCallStrategy()
        s.on_start(_config())
        s._indicator_state = {"atr_14_pct": 2.5, "rsi_14": 50.0}

        signal = s.on_tick(_tick())
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 22000.0
        assert signal.confidence == 0.7

    def test_no_signal_without_indicators(self) -> None:
        """No signal when indicators not warmed up."""
        s = CoveredCallStrategy()
        s.on_start(_config())
        assert s.on_tick(_tick()) is None

    def test_no_signal_rsi_too_high(self) -> None:
        """No signal when RSI is out of neutral zone (>60)."""
        s = CoveredCallStrategy()
        s.on_start(_config())
        s._indicator_state = {"atr_14_pct": 2.5, "rsi_14": 65.0}
        assert s.on_tick(_tick()) is None

    def test_no_signal_low_atr(self) -> None:
        """No signal when ATR% below floor."""
        s = CoveredCallStrategy()
        s.on_start(_config())
        s._indicator_state = {"atr_14_pct": 1.0, "rsi_14": 50.0}
        assert s.on_tick(_tick()) is None


class TestCoveredCallCrisis:
    def test_no_signal_when_crisis_disabled(self) -> None:
        """CRISIS regime disables strategy."""
        s = CoveredCallStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        s._indicator_state = {"atr_14_pct": 2.5, "rsi_14": 50.0}
        assert s.on_tick(_tick()) is None

    def test_re_enabled_after_crisis(self) -> None:
        """Strategy re-enables when regime changes from CRISIS."""
        s = CoveredCallStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True
        s.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)
        assert s._disabled is False


class TestCoveredCallCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        """Second signal within cooldown is suppressed."""
        s = CoveredCallStrategy()
        s.on_start(_config({"cooldown_seconds": 300}))
        s._indicator_state = {"atr_14_pct": 2.5, "rsi_14": 50.0}

        # First signal
        sig1 = s.on_tick(_tick())
        assert sig1 is not None

        # Within cooldown -- should be None
        sig2 = s.on_tick(_tick(timestamp=1_100_000))
        assert sig2 is None

    def test_signal_after_cooldown_expires(self) -> None:
        """Signal allowed after cooldown period."""
        s = CoveredCallStrategy()
        s.on_start(_config({"cooldown_seconds": 0.01}))
        s._indicator_state = {"atr_14_pct": 2.5, "rsi_14": 50.0}

        sig1 = s.on_tick(_tick())
        assert sig1 is not None

        time.sleep(0.02)
        sig2 = s.on_tick(_tick(timestamp=2_000_000))
        assert sig2 is not None


class TestCoveredCallLegs:
    def test_select_options_legs_returns_order(self) -> None:
        """select_options_legs returns single SELL CE OrderRequest."""
        from chetak_strategies.base import Signal

        s = CoveredCallStrategy()
        s.on_start(_config())
        signal = Signal(
            strategy_id="covered_call",
            symbol="NSE:NIFTY50",
            signal_type=SignalType.SELL,
            price=22000.0,
        )
        order = s.select_options_legs(signal)
        assert order is not None
        assert order.side == OrderSide.SELL
        assert "CE" in order.symbol
        assert order.quantity == 0

    def test_otm_strike_calculation(self) -> None:
        """OTM strike is ~3% above spot, rounded to nearest 10."""
        from chetak_strategies.base import Signal

        s = CoveredCallStrategy()
        s.on_start(_config({"otm_pct": 0.03}))
        signal = Signal(
            strategy_id="covered_call",
            symbol="NSE:NIFTY50",
            signal_type=SignalType.SELL,
            price=22000.0,
        )
        order = s.select_options_legs(signal)
        # 22000 * 1.03 = 22660 -> rounded to 22660
        assert order is not None
        assert order.symbol == "NSE:NIFTY5022660CE"


class TestCoveredCallRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("covered_call")
        assert cls is CoveredCallStrategy

    def test_regime_affinity_values(self) -> None:
        assert CoveredCallStrategy.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 1.0
        assert CoveredCallStrategy.regime_affinity[MarketRegime.CRISIS] == 0.0
        assert CoveredCallStrategy.regime_affinity[MarketRegime.TRENDING_UP] == 0.3


class TestCoveredCallConfig:
    def test_on_start_sets_params(self) -> None:
        s = CoveredCallStrategy()
        s.on_start(_config({"atr_floor_pct": 3.0, "otm_pct": 0.05}))
        assert s._atr_floor_pct == 3.0
        assert s._otm_pct == 0.05

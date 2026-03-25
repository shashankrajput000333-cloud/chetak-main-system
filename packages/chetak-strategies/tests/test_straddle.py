"""Tests for StraddleStrategy."""

from __future__ import annotations

import time

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import OrderSide, SignalType

from chetak_strategies.options.straddle import StraddleStrategy
from chetak_strategies.regime import MarketRegime


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_str",
        name="Test Straddle",
        strategy_type="straddle",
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


class TestStraddleSignal:
    def test_entry_signal_generated(self) -> None:
        """Signal when ADX rising, volume high, ATR% elevated."""
        s = StraddleStrategy()
        s.on_start(_config())
        # Set prev_adx so ADX is "rising"
        s._prev_adx = 18.0
        s._indicator_state = {
            "adx_14": 25.0,
            "volume_ratio": 1.5,
            "atr_14_pct": 1.5,
        }

        signal = s.on_tick(_tick())
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 22000.0
        assert 0.5 <= signal.confidence <= 1.0

    def test_no_signal_without_indicators(self) -> None:
        s = StraddleStrategy()
        s.on_start(_config())
        assert s.on_tick(_tick()) is None

    def test_no_signal_adx_falling(self) -> None:
        """No signal when ADX is falling (not building energy)."""
        s = StraddleStrategy()
        s.on_start(_config())
        s._prev_adx = 30.0  # higher than current -> falling
        s._indicator_state = {
            "adx_14": 25.0,
            "volume_ratio": 1.5,
            "atr_14_pct": 1.5,
        }
        assert s.on_tick(_tick()) is None

    def test_no_signal_low_volume(self) -> None:
        """No signal when volume ratio below threshold."""
        s = StraddleStrategy()
        s.on_start(_config())
        s._prev_adx = 18.0
        s._indicator_state = {
            "adx_14": 25.0,
            "volume_ratio": 1.0,
            "atr_14_pct": 1.5,
        }
        assert s.on_tick(_tick()) is None

    def test_no_signal_adx_below_threshold(self) -> None:
        """No signal when ADX below threshold."""
        s = StraddleStrategy()
        s.on_start(_config())
        s._prev_adx = 10.0
        s._indicator_state = {
            "adx_14": 15.0,
            "volume_ratio": 1.5,
            "atr_14_pct": 1.5,
        }
        assert s.on_tick(_tick()) is None


class TestStraddleCrisis:
    def test_no_signal_when_crisis_disabled(self) -> None:
        s = StraddleStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        s._prev_adx = 18.0
        s._indicator_state = {
            "adx_14": 25.0,
            "volume_ratio": 1.5,
            "atr_14_pct": 1.5,
        }
        assert s.on_tick(_tick()) is None

    def test_re_enabled_after_crisis(self) -> None:
        s = StraddleStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True
        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)
        assert s._disabled is False


class TestStraddleCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        s = StraddleStrategy()
        s.on_start(_config({"cooldown_seconds": 300}))
        s._prev_adx = 18.0
        s._indicator_state = {
            "adx_14": 25.0,
            "volume_ratio": 1.5,
            "atr_14_pct": 1.5,
        }
        assert s.on_tick(_tick()) is not None
        # Reset prev_adx so condition would trigger again
        s._prev_adx = 18.0
        assert s.on_tick(_tick(timestamp=1_100_000)) is None

    def test_signal_after_cooldown_expires(self) -> None:
        s = StraddleStrategy()
        s.on_start(_config({"cooldown_seconds": 0.01}))
        s._prev_adx = 18.0
        s._indicator_state = {
            "adx_14": 25.0,
            "volume_ratio": 1.5,
            "atr_14_pct": 1.5,
        }
        assert s.on_tick(_tick()) is not None
        time.sleep(0.02)
        s._prev_adx = 18.0
        assert s.on_tick(_tick(timestamp=2_000_000)) is not None


class TestStraddleLegs:
    def test_select_options_legs_returns_two_legs(self) -> None:
        """select_options_legs returns [BUY ATM CE, BUY ATM PE]."""
        from chetak_strategies.base import Signal

        s = StraddleStrategy()
        s.on_start(_config())
        signal = Signal(
            strategy_id="straddle",
            symbol="NSE:NIFTY50",
            signal_type=SignalType.BUY,
            price=22000.0,
        )
        legs = s.select_options_legs(signal)
        assert legs is not None
        assert len(legs) == 2

        call_leg, put_leg = legs
        assert call_leg.side == OrderSide.BUY
        assert "CE" in call_leg.symbol
        assert put_leg.side == OrderSide.BUY
        assert "PE" in put_leg.symbol

    def test_same_strike_for_both_legs(self) -> None:
        """Both legs use the same ATM strike."""
        from chetak_strategies.base import Signal

        s = StraddleStrategy()
        s.on_start(_config())
        signal = Signal(
            strategy_id="straddle",
            symbol="NSE:NIFTY50",
            signal_type=SignalType.BUY,
            price=22000.0,
        )
        legs = s.select_options_legs(signal)
        assert legs is not None
        # ATM strike = round(22000, -1) = 22000
        assert legs[0].symbol == "NSE:NIFTY5022000CE"
        assert legs[1].symbol == "NSE:NIFTY5022000PE"


class TestStraddleRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("straddle")
        assert cls is StraddleStrategy

    def test_regime_affinity_values(self) -> None:
        assert StraddleStrategy.regime_affinity[MarketRegime.HIGH_VOL_RANGE] == 1.0
        assert StraddleStrategy.regime_affinity[MarketRegime.CRISIS] == 0.0
        assert StraddleStrategy.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 0.2


class TestStraddleConfig:
    def test_on_start_sets_params(self) -> None:
        s = StraddleStrategy()
        s.on_start(_config({
            "adx_threshold": 25.0,
            "volume_ratio_min": 1.5,
            "atr_floor_pct": 2.0,
        }))
        assert s._adx_threshold == 25.0
        assert s._volume_ratio_min == 1.5
        assert s._atr_floor_pct == 2.0

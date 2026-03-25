"""Tests for BullCallSpreadStrategy."""

from __future__ import annotations

import time

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import OrderSide, SignalType

from chetak_strategies.options.bull_call_spread import BullCallSpreadStrategy
from chetak_strategies.regime import MarketRegime


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_bcs",
        name="Test Bull Call Spread",
        strategy_type="bull_call_spread",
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


class TestBullCallSpreadSignal:
    def test_entry_signal_generated(self) -> None:
        """Signal generated when RSI bullish, EMA crossover, volume high."""
        s = BullCallSpreadStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "rsi_14": 60.0,
            "ema_9": 22050.0,
            "ema_21": 21950.0,
            "volume_ratio": 1.5,
        }

        signal = s.on_tick(_tick())
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 22000.0
        assert 0.5 <= signal.confidence <= 1.0

    def test_no_signal_without_indicators(self) -> None:
        """No signal when indicators not warmed up."""
        s = BullCallSpreadStrategy()
        s.on_start(_config())
        assert s.on_tick(_tick()) is None

    def test_no_signal_rsi_below_threshold(self) -> None:
        """No signal when RSI below bullish threshold."""
        s = BullCallSpreadStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "rsi_14": 45.0,
            "ema_9": 22050.0,
            "ema_21": 21950.0,
            "volume_ratio": 1.5,
        }
        assert s.on_tick(_tick()) is None

    def test_no_signal_ema_bearish(self) -> None:
        """No signal when fast EMA below slow EMA."""
        s = BullCallSpreadStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "rsi_14": 60.0,
            "ema_9": 21900.0,
            "ema_21": 22050.0,
            "volume_ratio": 1.5,
        }
        assert s.on_tick(_tick()) is None

    def test_no_signal_low_volume(self) -> None:
        """No signal when volume ratio below 1.0."""
        s = BullCallSpreadStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "rsi_14": 60.0,
            "ema_9": 22050.0,
            "ema_21": 21950.0,
            "volume_ratio": 0.8,
        }
        assert s.on_tick(_tick()) is None


class TestBullCallSpreadCrisis:
    def test_no_signal_when_crisis_disabled(self) -> None:
        """CRISIS regime disables strategy."""
        s = BullCallSpreadStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        s._indicator_state = {
            "rsi_14": 60.0,
            "ema_9": 22050.0,
            "ema_21": 21950.0,
            "volume_ratio": 1.5,
        }
        assert s.on_tick(_tick()) is None

    def test_re_enabled_after_crisis(self) -> None:
        s = BullCallSpreadStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True
        s.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert s._disabled is False


class TestBullCallSpreadCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        """Second signal within cooldown is suppressed."""
        s = BullCallSpreadStrategy()
        s.on_start(_config({"cooldown_seconds": 300}))
        s._indicator_state = {
            "rsi_14": 60.0,
            "ema_9": 22050.0,
            "ema_21": 21950.0,
            "volume_ratio": 1.5,
        }
        assert s.on_tick(_tick()) is not None
        assert s.on_tick(_tick(timestamp=1_100_000)) is None

    def test_signal_after_cooldown_expires(self) -> None:
        s = BullCallSpreadStrategy()
        s.on_start(_config({"cooldown_seconds": 0.01}))
        s._indicator_state = {
            "rsi_14": 60.0,
            "ema_9": 22050.0,
            "ema_21": 21950.0,
            "volume_ratio": 1.5,
        }
        assert s.on_tick(_tick()) is not None
        time.sleep(0.02)
        assert s.on_tick(_tick(timestamp=2_000_000)) is not None


class TestBullCallSpreadLegs:
    def test_select_options_legs_returns_two_legs(self) -> None:
        """select_options_legs returns [BUY ATM CE, SELL OTM CE]."""
        from chetak_strategies.base import Signal

        s = BullCallSpreadStrategy()
        s.on_start(_config())
        signal = Signal(
            strategy_id="bull_call_spread",
            symbol="NSE:NIFTY50",
            signal_type=SignalType.BUY,
            price=22000.0,
        )
        legs = s.select_options_legs(signal)
        assert legs is not None
        assert len(legs) == 2

        buy_leg, sell_leg = legs
        assert buy_leg.side == OrderSide.BUY
        assert "CE" in buy_leg.symbol
        assert sell_leg.side == OrderSide.SELL
        assert "CE" in sell_leg.symbol

    def test_spread_strike_separation(self) -> None:
        """OTM strike is above ATM strike by spread_width_pct."""
        from chetak_strategies.base import Signal

        s = BullCallSpreadStrategy()
        s.on_start(_config({"spread_width_pct": 0.03}))
        signal = Signal(
            strategy_id="bull_call_spread",
            symbol="NSE:NIFTY50",
            signal_type=SignalType.BUY,
            price=22000.0,
        )
        legs = s.select_options_legs(signal)
        assert legs is not None
        # ATM: round(22000, -1) = 22000
        assert legs[0].symbol == "NSE:NIFTY5022000CE"
        # OTM: round(22000 * 1.03, -1) = round(22660, -1) = 22660
        assert legs[1].symbol == "NSE:NIFTY5022660CE"


class TestBullCallSpreadRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("bull_call_spread")
        assert cls is BullCallSpreadStrategy

    def test_regime_affinity_values(self) -> None:
        assert BullCallSpreadStrategy.regime_affinity[MarketRegime.TRENDING_UP] == 1.0
        assert BullCallSpreadStrategy.regime_affinity[MarketRegime.CRISIS] == 0.0


class TestBullCallSpreadConfig:
    def test_on_start_sets_params(self) -> None:
        s = BullCallSpreadStrategy()
        s.on_start(_config({"rsi_threshold": 60.0, "spread_width_pct": 0.05}))
        assert s._rsi_threshold == 60.0
        assert s._spread_width_pct == 0.05

"""Tests for IronCondorStrategy."""

from __future__ import annotations

import time

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import OrderSide, SignalType

from chetak_strategies.options.iron_condor import IronCondorStrategy
from chetak_strategies.regime import MarketRegime


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_ic",
        name="Test Iron Condor",
        strategy_type="iron_condor",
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


class TestIronCondorSignal:
    def test_entry_signal_generated(self) -> None:
        """Signal when ADX low, ATR% elevated, RSI neutral."""
        s = IronCondorStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 15.0,
            "atr_14_pct": 1.5,
            "rsi_14": 50.0,
        }

        signal = s.on_tick(_tick())
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.confidence == 0.65

    def test_no_signal_without_indicators(self) -> None:
        s = IronCondorStrategy()
        s.on_start(_config())
        assert s.on_tick(_tick()) is None

    def test_no_signal_adx_too_high(self) -> None:
        """No signal when ADX > ceiling (trending market)."""
        s = IronCondorStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 30.0,
            "atr_14_pct": 1.5,
            "rsi_14": 50.0,
        }
        assert s.on_tick(_tick()) is None

    def test_no_signal_low_atr(self) -> None:
        """No signal when ATR% below floor (not enough premium)."""
        s = IronCondorStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 15.0,
            "atr_14_pct": 0.5,
            "rsi_14": 50.0,
        }
        assert s.on_tick(_tick()) is None

    def test_no_signal_rsi_extreme(self) -> None:
        """No signal when RSI outside neutral zone."""
        s = IronCondorStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 15.0,
            "atr_14_pct": 1.5,
            "rsi_14": 70.0,
        }
        assert s.on_tick(_tick()) is None


class TestIronCondorCrisis:
    def test_no_signal_when_crisis_disabled(self) -> None:
        s = IronCondorStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        s._indicator_state = {
            "adx_14": 15.0,
            "atr_14_pct": 1.5,
            "rsi_14": 50.0,
        }
        assert s.on_tick(_tick()) is None

    def test_re_enabled_after_crisis(self) -> None:
        s = IronCondorStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True
        s.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)
        assert s._disabled is False


class TestIronCondorCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        s = IronCondorStrategy()
        s.on_start(_config({"cooldown_seconds": 300}))
        s._indicator_state = {
            "adx_14": 15.0,
            "atr_14_pct": 1.5,
            "rsi_14": 50.0,
        }
        assert s.on_tick(_tick()) is not None
        assert s.on_tick(_tick(timestamp=1_100_000)) is None

    def test_signal_after_cooldown_expires(self) -> None:
        s = IronCondorStrategy()
        s.on_start(_config({"cooldown_seconds": 0.01}))
        s._indicator_state = {
            "adx_14": 15.0,
            "atr_14_pct": 1.5,
            "rsi_14": 50.0,
        }
        assert s.on_tick(_tick()) is not None
        time.sleep(0.02)
        assert s.on_tick(_tick(timestamp=2_000_000)) is not None


class TestIronCondorLegs:
    def test_select_options_legs_returns_four_legs(self) -> None:
        """select_options_legs returns 4-leg iron condor."""
        from chetak_strategies.base import Signal

        s = IronCondorStrategy()
        s.on_start(_config())
        signal = Signal(
            strategy_id="iron_condor",
            symbol="NSE:NIFTY50",
            signal_type=SignalType.SELL,
            price=22000.0,
        )
        legs = s.select_options_legs(signal)
        assert legs is not None
        assert len(legs) == 4

        # Verify leg structure: sell put, buy put, sell call, buy call
        assert legs[0].side == OrderSide.SELL
        assert "PE" in legs[0].symbol
        assert legs[1].side == OrderSide.BUY
        assert "PE" in legs[1].symbol
        assert legs[2].side == OrderSide.SELL
        assert "CE" in legs[2].symbol
        assert legs[3].side == OrderSide.BUY
        assert "CE" in legs[3].symbol

    def test_wing_strikes_outside_inner_strikes(self) -> None:
        """Bought wings are further OTM than sold strikes."""
        from chetak_strategies.base import Signal

        s = IronCondorStrategy()
        s.on_start(_config({"inner_offset_pct": 0.03, "wing_width_pct": 0.02}))
        signal = Signal(
            strategy_id="iron_condor",
            symbol="NSE:NIFTY50",
            signal_type=SignalType.SELL,
            price=22000.0,
        )
        legs = s.select_options_legs(signal)
        assert legs is not None
        # Put wing buy strike < put sell strike
        # Extract numeric strike from symbol (e.g., "NSE:NIFTY5021340PE" -> 21340)
        put_sell = int(legs[0].symbol.replace("PE", "").split("NSE:NIFTY50")[1])
        put_buy = int(legs[1].symbol.replace("PE", "").split("NSE:NIFTY50")[1])
        call_sell = int(legs[2].symbol.replace("CE", "").split("NSE:NIFTY50")[1])
        call_buy = int(legs[3].symbol.replace("CE", "").split("NSE:NIFTY50")[1])

        assert put_buy < put_sell  # further OTM put
        assert call_buy > call_sell  # further OTM call


class TestIronCondorRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("iron_condor")
        assert cls is IronCondorStrategy

    def test_regime_affinity_values(self) -> None:
        assert IronCondorStrategy.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 1.0
        assert IronCondorStrategy.regime_affinity[MarketRegime.CRISIS] == 0.0
        assert IronCondorStrategy.regime_affinity[MarketRegime.TRENDING_UP] == 0.2


class TestIronCondorConfig:
    def test_on_start_sets_params(self) -> None:
        s = IronCondorStrategy()
        s.on_start(_config({
            "adx_ceiling": 25.0,
            "inner_offset_pct": 0.05,
            "wing_width_pct": 0.03,
        }))
        assert s._adx_ceiling == 25.0
        assert s._inner_offset_pct == 0.05
        assert s._wing_width_pct == 0.03

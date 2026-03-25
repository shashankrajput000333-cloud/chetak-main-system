"""Tests for PivotBounceStrategy -- bounce off standard pivot S/R levels."""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.pivot_bounce import PivotBounceStrategy
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import STRATEGY_REGISTRY

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_pivot",
        name="Pivot Bounce",
        strategy_type="pivot_bounce",
        symbols=["NSE:RELIANCE-EQ"],
        params=params or {},
    )


def _tick(
    symbol: str = "NSE:RELIANCE-EQ",
    price: float = 100.0,
    volume: int = 1000,
    timestamp: int = 1_000_000,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=timestamp,
        price=price,
        volume=volume,
    )


class _FakeDaily:
    """Fake daily OHLC: P=100, R1=105, R2=110, S1=95, S2=90."""

    high: float = 105.0
    low: float = 95.0
    close: float = 100.0


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPivotCalculation:
    def test_correct_pivot_values(self) -> None:
        """P=100, R1=105, R2=110, S1=95, S2=90 with H=105, L=95, C=100."""
        s = PivotBounceStrategy()
        s.on_start(_config())
        s._daily_ohlc = _FakeDaily()
        sym = "NSE:RELIANCE-EQ"

        # Trigger pivot computation by sending a tick
        s._indicator_state = {"rsi_14": 50.0, "stoch_k": 50.0, "stoch_d": 50.0}
        s.on_tick(_tick(symbol=sym, price=100.0))

        pivots = s._pivots[sym]
        assert pivots["P"] == 100.0
        assert pivots["R1"] == 105.0
        assert pivots["R2"] == 110.0
        assert pivots["S1"] == 95.0
        assert pivots["S2"] == 90.0


class TestBuyOnS1Bounce:
    def test_buy_signal_at_s1(self) -> None:
        """BUY when price near S1, RSI < 40, stoch_k < stoch_d."""
        s = PivotBounceStrategy()
        s.on_start(_config())
        sym = "NSE:RELIANCE-EQ"
        s._pivots[sym] = {"P": 100, "R1": 105, "R2": 110, "S1": 95, "S2": 90}
        s._prev_price[sym] = 96.0

        s._indicator_state = {"rsi_14": 35.0, "stoch_k": 25.0, "stoch_d": 30.0}
        sig = s.on_tick(_tick(symbol=sym, price=95.05, timestamp=1_000_000))

        assert sig is not None
        assert sig.signal_type == SignalType.BUY
        assert sig.confidence == 0.6
        assert sig.metadata["level"] == "S1"


class TestSellOnR1Rejection:
    def test_sell_signal_at_r1(self) -> None:
        """SELL when price near R1, RSI > 60, stoch_k > stoch_d."""
        s = PivotBounceStrategy()
        s.on_start(_config())
        sym = "NSE:RELIANCE-EQ"
        s._pivots[sym] = {"P": 100, "R1": 105, "R2": 110, "S1": 95, "S2": 90}
        s._prev_price[sym] = 104.0

        s._indicator_state = {"rsi_14": 65.0, "stoch_k": 80.0, "stoch_d": 75.0}
        sig = s.on_tick(_tick(symbol=sym, price=104.95, timestamp=1_000_000))

        assert sig is not None
        assert sig.signal_type == SignalType.SELL
        assert sig.confidence == 0.6
        assert sig.metadata["level"] == "R1"


class TestNoSignalWithoutRSIConfirmation:
    def test_no_signal_rsi_neutral(self) -> None:
        """No signal at S1 when RSI=55 (above min_rsi_support=40)."""
        s = PivotBounceStrategy()
        s.on_start(_config())
        sym = "NSE:RELIANCE-EQ"
        s._pivots[sym] = {"P": 100, "R1": 105, "R2": 110, "S1": 95, "S2": 90}
        s._prev_price[sym] = 96.0

        s._indicator_state = {"rsi_14": 55.0, "stoch_k": 25.0, "stoch_d": 30.0}
        sig = s.on_tick(_tick(symbol=sym, price=95.05, timestamp=1_000_000))

        assert sig is None


class TestNoSignalAwayFromPivot:
    def test_no_signal_mid_range(self) -> None:
        """No signal when price=98 is not near any pivot level."""
        s = PivotBounceStrategy()
        s.on_start(_config())
        sym = "NSE:RELIANCE-EQ"
        s._pivots[sym] = {"P": 100, "R1": 105, "R2": 110, "S1": 95, "S2": 90}
        s._prev_price[sym] = 97.0

        s._indicator_state = {"rsi_14": 35.0, "stoch_k": 25.0, "stoch_d": 30.0}
        sig = s.on_tick(_tick(symbol=sym, price=98.0, timestamp=1_000_000))

        assert sig is None


class TestS2HigherConfidence:
    def test_s2_bounce_higher_confidence(self) -> None:
        """S2 bounce gives confidence >= 0.7."""
        s = PivotBounceStrategy()
        s.on_start(_config())
        sym = "NSE:RELIANCE-EQ"
        s._pivots[sym] = {"P": 100, "R1": 105, "R2": 110, "S1": 95, "S2": 90}
        s._prev_price[sym] = 91.0

        s._indicator_state = {"rsi_14": 30.0, "stoch_k": 20.0, "stoch_d": 25.0}
        sig = s.on_tick(_tick(symbol=sym, price=90.05, timestamp=1_000_000))

        assert sig is not None
        assert sig.signal_type == SignalType.BUY
        assert sig.confidence >= 0.7
        assert sig.metadata["level"] == "S2"


class TestRegimeAffinity:
    def test_low_vol_range_affinity(self) -> None:
        """LOW_VOL_RANGE regime affinity is 1.2."""
        s = PivotBounceStrategy()
        assert s.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 1.2


class TestGracefulWithoutDailyOHLC:
    def test_no_daily_ohlc_returns_none(self) -> None:
        """on_tick returns None when _daily_ohlc is not set."""
        s = PivotBounceStrategy()
        s.on_start(_config())
        s._indicator_state = {"rsi_14": 35.0, "stoch_k": 25.0, "stoch_d": 30.0}
        sig = s.on_tick(_tick(price=95.0))
        assert sig is None


class TestRegistry:
    def test_registered(self) -> None:
        """pivot_bounce is in the strategy registry."""
        assert "pivot_bounce" in STRATEGY_REGISTRY

"""Tests for Pair Trading Strategy -- market-neutral mean reversion on correlated pairs."""

from __future__ import annotations

from collections import deque

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.pair_trading import PairTradingStrategy


def _config(params: dict | None = None) -> StrategyConfig:
    default: dict = {
        "pairs": [["NSE:HDFCBANK-EQ", "NSE:ICICIBANK-EQ"]],
        "z_entry": 2.0,
        "z_stop": 3.0,
        "lookback": 20,
        "min_correlation": 0.7,
    }
    if params:
        default.update(params)
    return StrategyConfig(
        strategy_id="test_pt",
        name="Test PT",
        strategy_type="pair_trading",
        symbols=["NSE:HDFCBANK-EQ", "NSE:ICICIBANK-EQ"],
        params=default,
    )


def _setup_with_spread(z_score: float) -> tuple[PairTradingStrategy, float]:
    """Pre-populate spread buffer so that on_tick produces the given z-score.

    Buffer gets 19 entries at mean=2.0.  Prices are set so the tick
    (symbol A) appends the 20th entry at mean + z * std, completing the
    lookback window and triggering evaluation.
    """
    s = PairTradingStrategy()
    s.on_start(_config())
    pair_key = "NSE:HDFCBANK-EQ|NSE:ICICIBANK-EQ"
    mean_spread = 2.0
    std = 0.5
    target_spread = mean_spread + z_score * std
    # 19 entries at the mean -- on_tick will append the 20th
    s._spread_buf[pair_key] = deque([mean_spread] * 19, maxlen=20)
    # Set prices so that price_A / price_B == target_spread
    price_b = 800.0
    price_a = target_spread * price_b
    s._prices["NSE:HDFCBANK-EQ"] = price_a
    s._prices["NSE:ICICIBANK-EQ"] = price_b
    return s, price_a


def _tick(
    symbol: str = "NSE:HDFCBANK-EQ",
    price: float = 1600.0,
    timestamp: int = 1_000_000,
) -> NormalizedTick:
    return NormalizedTick(symbol=symbol, timestamp=timestamp, price=price, volume=1000)


class TestPairTradingLongSpread:
    def test_buy_when_z_below_neg_entry(self) -> None:
        """LONG spread (BUY A) when z < -z_entry."""
        s, price_a = _setup_with_spread(z_score=-2.5)
        signal = s.on_tick(_tick(symbol="NSE:HDFCBANK-EQ", price=price_a, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.symbol == "NSE:HDFCBANK-EQ"
        assert signal.metadata["z_score"] < -2.0


class TestPairTradingShortSpread:
    def test_sell_when_z_above_entry(self) -> None:
        """SHORT spread (SELL A) when z > z_entry."""
        s, price_a = _setup_with_spread(z_score=2.5)
        signal = s.on_tick(_tick(symbol="NSE:HDFCBANK-EQ", price=price_a, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.symbol == "NSE:HDFCBANK-EQ"
        assert signal.metadata["z_score"] > 2.0


class TestPairTradingNoSignal:
    def test_no_signal_when_z_near_zero(self) -> None:
        """No signal when z-score within entry threshold (spread at mean)."""
        s = PairTradingStrategy()
        s.on_start(_config())
        pair_key = "NSE:HDFCBANK-EQ|NSE:ICICIBANK-EQ"
        # Buffer with mild variation around mean=2.0, stdev~0.1
        values = [1.9, 2.1, 1.95, 2.05, 2.0, 1.9, 2.1, 1.95, 2.05, 2.0,
                  1.9, 2.1, 1.95, 2.05, 2.0, 1.9, 2.1, 1.95, 2.05]
        s._spread_buf[pair_key] = deque(values, maxlen=20)
        # Prices that produce spread = 2.0 (right at the mean -> z ~ 0)
        s._prices["NSE:HDFCBANK-EQ"] = 1600.0
        s._prices["NSE:ICICIBANK-EQ"] = 800.0
        signal = s.on_tick(_tick(symbol="NSE:HDFCBANK-EQ", price=1600.0, timestamp=1_000_000))
        assert signal is None

    def test_no_signal_when_correlation_low(self) -> None:
        """No signal when pair is unstable (high coefficient of variation)."""
        s = PairTradingStrategy()
        s.on_start(_config())
        pair_key = "NSE:HDFCBANK-EQ|NSE:ICICIBANK-EQ"
        # Alternating values produce high CV -> unstable pair
        s._spread_buf[pair_key] = deque([1.0, 3.0] * 10, maxlen=20)
        s._prices["NSE:HDFCBANK-EQ"] = 1600.0
        s._prices["NSE:ICICIBANK-EQ"] = 800.0
        signal = s.on_tick(_tick(symbol="NSE:HDFCBANK-EQ", price=1600.0, timestamp=1_000_000))
        assert signal is None


class TestPairTradingSpreadCalc:
    def test_spread_stored_on_tick(self) -> None:
        """Ticking both symbols stores prices and updates spread buffer."""
        s = PairTradingStrategy()
        s.on_start(_config())
        s.on_tick(_tick(symbol="NSE:HDFCBANK-EQ", price=1600.0, timestamp=1_000_000))
        assert s._prices["NSE:HDFCBANK-EQ"] == 1600.0

        s.on_tick(_tick(symbol="NSE:ICICIBANK-EQ", price=800.0, timestamp=1_000_001))
        assert s._prices["NSE:ICICIBANK-EQ"] == 800.0

        pair_key = "NSE:HDFCBANK-EQ|NSE:ICICIBANK-EQ"
        assert len(s._spread_buf[pair_key]) == 1
        assert abs(s._spread_buf[pair_key][0] - 2.0) < 1e-9


class TestPairTradingConfig:
    def test_custom_pairs(self) -> None:
        """Custom pair config is parsed correctly."""
        custom = _config({"pairs": [["NSE:RELIANCE-EQ", "NSE:TCS-EQ"]]})
        s = PairTradingStrategy()
        s.on_start(custom)
        assert s._pairs == [("NSE:RELIANCE-EQ", "NSE:TCS-EQ")]
        assert "NSE:RELIANCE-EQ|NSE:TCS-EQ" in s._spread_buf


class TestPairTradingMetadata:
    def test_z_stop_in_metadata(self) -> None:
        """Signal metadata contains z_stop from config."""
        s, price_a = _setup_with_spread(z_score=-2.5)
        signal = s.on_tick(_tick(symbol="NSE:HDFCBANK-EQ", price=price_a, timestamp=1_000_000))
        assert signal is not None
        assert signal.metadata["z_stop"] == 3.0
        assert signal.metadata["z_target"] == 0


class TestPairTradingCooldown:
    def test_cooldown_blocks_rapid_signals(self) -> None:
        """Second signal within cooldown window is suppressed."""
        s, price_a = _setup_with_spread(z_score=-2.5)
        # First signal at t=1_000_000
        sig1 = s.on_tick(_tick(symbol="NSE:HDFCBANK-EQ", price=price_a, timestamp=1_000_000))
        assert sig1 is not None

        # Second signal at t=1_100_000 (within 600_000ms cooldown)
        sig2 = s.on_tick(_tick(symbol="NSE:HDFCBANK-EQ", price=price_a, timestamp=1_100_000))
        assert sig2 is None


class TestPairTradingRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("pair_trading")
        assert cls is PairTradingStrategy

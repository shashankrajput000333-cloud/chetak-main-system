"""Tests for the Fibonacci Retracement Strategy."""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.fibonacci_retracement import (
    FibonacciRetracementStrategy,
)
from chetak_strategies.regime import MarketRegime


def _make_tick(
    symbol: str = "NSE:RELIANCE",
    price: float = 100.0,
    timestamp: int = 1_700_000_000_000,
    volume: int = 1000,
) -> NormalizedTick:
    """Create a NormalizedTick for testing."""
    return NormalizedTick(
        symbol=symbol,
        price=price,
        timestamp=timestamp,
        volume=volume,
        bid=price - 0.05,
        ask=price + 0.05,
        sequence=0,
    )


def _make_config(
    strategy_id: str = "fib-1",
    params: dict | None = None,
) -> StrategyConfig:
    """Create a StrategyConfig for testing."""
    return StrategyConfig(
        strategy_id=strategy_id,
        name="fibonacci_retracement",
        strategy_type="fibonacci_retracement",
        symbols=["NSE:RELIANCE"],
        params=params or {},
    )


def _build_uptrend_indicators(
    *,
    adx: float = 30.0,
    ema_9: float = 108.0,
    ema_21: float = 105.0,
    fib_618: float = 103.82,
    fib_500: float = 105.0,
    fib_786: float = 102.14,
    fib_swing_high: float = 110.0,
    fib_swing_low: float = 100.0,
) -> dict[str, float]:
    """Build indicator dict for uptrend scenario with Fibonacci levels."""
    return {
        "adx_14": adx,
        "ema_9": ema_9,
        "ema_21": ema_21,
        "fib_618": fib_618,
        "fib_500": fib_500,
        "fib_786": fib_786,
        "fib_swing_high": fib_swing_high,
        "fib_swing_low": fib_swing_low,
        "fib_236": 107.64,
        "fib_382": 106.18,
    }


class TestFibonacciRetracementSetup:
    """Test strategy initialization and configuration."""

    def test_name_and_version(self) -> None:
        strategy = FibonacciRetracementStrategy()
        assert strategy.name == "fibonacci_retracement"
        assert strategy.version == "1.0.0"

    def test_regime_affinity_values(self) -> None:
        strategy = FibonacciRetracementStrategy()
        assert strategy.regime_affinity[MarketRegime.TRENDING_UP] == 1.2
        assert strategy.regime_affinity[MarketRegime.TRENDING_DOWN] == 0.3
        assert strategy.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 0.4
        assert strategy.regime_affinity[MarketRegime.HIGH_VOL_RANGE] == 0.6
        assert strategy.regime_affinity[MarketRegime.CRISIS] == 0.0

    def test_on_start_sets_config(self) -> None:
        strategy = FibonacciRetracementStrategy()
        config = _make_config(params={"adx_threshold": 25.0})
        strategy.on_start(config)
        assert strategy.config == config
        assert strategy._adx_threshold == 25.0

    def test_on_start_default_params(self) -> None:
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())
        assert strategy._adx_threshold == 20.0
        assert strategy._min_interval_ms == 300_000


class TestFibonacciRetracementSignals:
    """Test signal generation logic."""

    def test_uptrend_fib_618_bounce_generates_buy(self) -> None:
        """Price touches 61.8%, then bounces above -> BUY signal."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        indicators = _build_uptrend_indicators(fib_618=103.82)

        # Step 1: Price dips to fib_618 level (touch)
        strategy._indicator_state = indicators
        touch_tick = _make_tick(price=103.50, timestamp=1_700_000_000_000)
        result = strategy.on_tick(touch_tick)
        assert result is None  # Touch registered, no signal yet

        # Step 2: Price bounces back above fib_618 (confirmation)
        strategy._indicator_state = indicators
        bounce_tick = _make_tick(price=104.50, timestamp=1_700_000_060_000)
        result = strategy.on_tick(bounce_tick)

        assert result is not None
        assert result.signal_type == SignalType.BUY
        assert result.symbol == "NSE:RELIANCE"
        assert result.price == 104.50
        assert 0.0 < result.confidence <= 1.0

    def test_signal_metadata_has_take_profit_and_stop_loss(self) -> None:
        """Signal metadata includes TP at swing high and SL at fib_786."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        indicators = _build_uptrend_indicators(
            fib_swing_high=110.0,
            fib_786=102.14,
        )

        # Touch then bounce
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))
        strategy._indicator_state = indicators
        result = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))

        assert result is not None
        assert result.metadata["take_profit"] == 110.0
        assert result.metadata["stop_loss"] == 102.14

    def test_downtrend_no_signal(self) -> None:
        """EMA_9 < EMA_21 (downtrend) -> no signal even with fib touch."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        # Downtrend: EMA_9 < EMA_21
        indicators = _build_uptrend_indicators(ema_9=103.0, ema_21=105.0)

        # Touch
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))

        # Bounce attempt
        strategy._indicator_state = indicators
        result = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))
        assert result is None

    def test_weak_adx_no_signal(self) -> None:
        """ADX < 20 (weak trend) -> no signal."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        indicators = _build_uptrend_indicators(adx=15.0)

        # Touch
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))

        # Bounce
        strategy._indicator_state = indicators
        result = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))
        assert result is None

    def test_cooldown_respected(self) -> None:
        """Second signal within 5 minutes is suppressed."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        indicators = _build_uptrend_indicators()

        # First signal: touch + bounce
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))
        strategy._indicator_state = indicators
        sig1 = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))
        assert sig1 is not None  # First signal goes through

        # Second touch+bounce within cooldown (2 minutes later)
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_180_000))
        strategy._indicator_state = indicators
        sig2 = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_240_000))
        assert sig2 is None  # Cooldown suppresses

    def test_signal_after_cooldown_expires(self) -> None:
        """Signal after cooldown period passes is allowed."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        indicators = _build_uptrend_indicators()

        # First signal
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))
        strategy._indicator_state = indicators
        sig1 = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))
        assert sig1 is not None

        # Second signal after cooldown (6 minutes later = 360_000 ms > 300_000 ms)
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_420_000))
        strategy._indicator_state = indicators
        sig2 = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_480_000))
        assert sig2 is not None

    def test_no_signal_without_touch(self) -> None:
        """Price above fib_618 without prior touch -> no signal."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        indicators = _build_uptrend_indicators()

        # Price above fib_618, no prior touch
        strategy._indicator_state = indicators
        result = strategy.on_tick(_make_tick(price=106.0, timestamp=1_700_000_000_000))
        assert result is None

    def test_missing_indicator_keys_no_signal(self) -> None:
        """Missing Fibonacci levels -> no signal."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        # Only partial indicators (no fib levels)
        strategy._indicator_state = {"adx_14": 30.0, "ema_9": 108.0, "ema_21": 105.0}
        result = strategy.on_tick(_make_tick(price=104.0))
        assert result is None

    def test_empty_indicators_no_signal(self) -> None:
        """Empty indicator dict -> no signal."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        strategy._indicator_state = {}
        result = strategy.on_tick(_make_tick(price=104.0))
        assert result is None


class TestFibonacciRetracementRegime:
    """Test regime adjustment behavior."""

    def test_crisis_disables_strategy(self) -> None:
        """CRISIS regime -> disabled, no signals."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        strategy.adjust_for_regime(MarketRegime.CRISIS)
        assert strategy._disabled is True

        indicators = _build_uptrend_indicators()
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))
        strategy._indicator_state = indicators
        result = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))
        assert result is None

    def test_crisis_then_trending_reenables(self) -> None:
        """Switching from CRISIS to TRENDING_UP re-enables strategy."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        strategy.adjust_for_regime(MarketRegime.CRISIS)
        assert strategy._disabled is True

        strategy.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert strategy._disabled is False

    def test_high_vol_uses_fib_500(self) -> None:
        """HIGH_VOL_RANGE regime -> entry key switches to fib_500."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        strategy.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)
        assert strategy._entry_fib_key == "fib_500"

    def test_trending_up_uses_fib_618(self) -> None:
        """TRENDING_UP regime -> entry key stays at fib_618."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        # First switch to HIGH_VOL to change it
        strategy.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)
        assert strategy._entry_fib_key == "fib_500"

        # Then switch back to trending
        strategy.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert strategy._entry_fib_key == "fib_618"

    def test_high_vol_regime_signal_with_fib_500_touch(self) -> None:
        """In HIGH_VOL regime, touching fib_500 (not fib_618) triggers signal."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())
        strategy.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)

        indicators = _build_uptrend_indicators(fib_500=105.0)

        # Touch fib_500 level
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=104.8, timestamp=1_700_000_000_000))

        # Bounce above fib_500
        strategy._indicator_state = indicators
        result = strategy.on_tick(_make_tick(price=105.5, timestamp=1_700_000_060_000))
        assert result is not None
        assert result.signal_type == SignalType.BUY


class TestFibonacciRetracementCleanup:
    """Test strategy cleanup."""

    def test_on_stop_clears_state(self) -> None:
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        # Simulate some state
        strategy._near_fib_618["NSE:RELIANCE"] = True
        strategy._last_signal_time["NSE:RELIANCE"] = 1_700_000_000_000

        strategy.on_stop()

        assert strategy._near_fib_618 == {}
        assert strategy._last_signal_time == {}


class TestFibonacciRetracementConfidence:
    """Test confidence scoring."""

    def test_confidence_increases_with_adx(self) -> None:
        """Higher ADX -> higher confidence."""
        strategy_low = FibonacciRetracementStrategy()
        strategy_low.on_start(_make_config())

        strategy_high = FibonacciRetracementStrategy()
        strategy_high.on_start(_make_config())

        # Low ADX signal
        indicators_low = _build_uptrend_indicators(adx=22.0)
        strategy_low._indicator_state = indicators_low
        strategy_low.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))
        strategy_low._indicator_state = indicators_low
        sig_low = strategy_low.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))

        # High ADX signal
        indicators_high = _build_uptrend_indicators(adx=45.0)
        strategy_high._indicator_state = indicators_high
        strategy_high.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))
        strategy_high._indicator_state = indicators_high
        sig_high = strategy_high.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))

        assert sig_low is not None
        assert sig_high is not None
        assert sig_high.confidence > sig_low.confidence

    def test_confidence_clamped_to_0_1(self) -> None:
        """Confidence is always in [0, 1] range."""
        strategy = FibonacciRetracementStrategy()
        strategy.on_start(_make_config())

        indicators = _build_uptrend_indicators(adx=80.0)  # Very high ADX
        strategy._indicator_state = indicators
        strategy.on_tick(_make_tick(price=103.50, timestamp=1_700_000_000_000))
        strategy._indicator_state = indicators
        result = strategy.on_tick(_make_tick(price=104.50, timestamp=1_700_000_060_000))

        assert result is not None
        assert 0.0 <= result.confidence <= 1.0

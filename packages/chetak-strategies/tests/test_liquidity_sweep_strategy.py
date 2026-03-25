"""Tests for LiquiditySweepStrategy -- ICT-style false breakout reversal.

Entry after confirmed sweep of key liquidity levels.
Requires _daily_ohlc injection for prev_high/prev_low/daily_open.
"""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.liquidity_sweep import LiquiditySweepStrategy
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import STRATEGY_REGISTRY

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_SYM = "NSE:RELIANCE-EQ"
_T_START = 1_741_228_500_000  # 09:15 IST


class _FakeDaily:
    """Fake daily OHLC: prev_high=1050, prev_low=980, open=1010."""

    def __init__(
        self,
        high: float = 1050.0,
        low: float = 980.0,
        close: float = 1020.0,
        open_: float = 1010.0,
    ) -> None:
        self.high = high
        self.low = low
        self.close = close
        self.open = open_


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_liq_sweep",
        name="Liquidity Sweep",
        strategy_type="liquidity_sweep",
        symbols=[_SYM],
        params=params or {},
    )


def _tick(
    symbol: str = _SYM,
    price: float = 1000.0,
    volume: int = 1000,
    timestamp: int = _T_START,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=timestamp,
        price=price,
        volume=volume,
    )


def _make_strategy(
    params: dict | None = None,
    daily: _FakeDaily | None = None,
) -> LiquiditySweepStrategy:
    """Create a fully configured strategy with default config."""
    s = LiquiditySweepStrategy()
    s.on_start(_config(params or {"sweep_tolerance_pct": 0.3, "confirmation_bars": 3}))
    if daily is not None:
        s._daily_ohlc = daily
    return s


def _feed_baseline(
    s: LiquiditySweepStrategy,
    price: float = 1040.0,
    count: int = 6,
    start_ts: int = _T_START,
) -> int:
    """Feed baseline ticks to build enough history. Returns next timestamp."""
    ts = start_ts
    for i in range(count):
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=price, volume=100, timestamp=ts))
        ts += 60_000
    return ts


# ---------------------------------------------------------------------------
# Tests: Sweep Detected -> Signal Generated
# ---------------------------------------------------------------------------


class TestSweepSignalGeneration:
    def test_sweep_above_prev_high_generates_sell(self) -> None:
        """Sweep above prev_high with reversal -> SELL signal."""
        s = _make_strategy(daily=_FakeDaily(high=1050.0, low=980.0))
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}

        # Feed baseline ticks below the level
        ts = _feed_baseline(s, price=1040.0, count=6)

        # Sweep bar: price pierces above 1050 by ~0.19%
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=1051.5, volume=200, timestamp=ts))
        ts += 60_000

        # Reversal bar: price back below 1050
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        sig = s.on_tick(_tick(price=1048.0, volume=100, timestamp=ts))

        assert sig is not None
        assert sig.signal_type == SignalType.SELL
        assert sig.metadata["level_type"] == "prev_high"
        assert sig.metadata["sweep_direction"] == "above"
        assert sig.metadata["stop"] == sig.metadata["sweep_extreme"]

    def test_sweep_below_prev_low_generates_buy(self) -> None:
        """Sweep below prev_low with reversal -> BUY signal."""
        s = _make_strategy(daily=_FakeDaily(high=1050.0, low=980.0))
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}

        # Feed baseline ticks above the level
        ts = _feed_baseline(s, price=990.0, count=6)

        # Sweep bar: price pierces below 980 by ~0.2%
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=978.5, volume=200, timestamp=ts))
        ts += 60_000

        # Reversal bar: price back above 980
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        sig = s.on_tick(_tick(price=982.0, volume=100, timestamp=ts))

        assert sig is not None
        assert sig.signal_type == SignalType.BUY
        assert sig.metadata["level_type"] == "prev_low"
        assert sig.metadata["sweep_direction"] == "below"


# ---------------------------------------------------------------------------
# Tests: No Daily OHLC -> No Signal
# ---------------------------------------------------------------------------


class TestNoDailyOHLC:
    def test_no_signal_without_daily_ohlc(self) -> None:
        """Without _daily_ohlc set, on_tick returns None."""
        s = _make_strategy()  # No daily data
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        sig = s.on_tick(_tick(price=1040.0, timestamp=_T_START))
        assert sig is None


# ---------------------------------------------------------------------------
# Tests: Cooldown
# ---------------------------------------------------------------------------


class TestCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        """Second sweep within cooldown_ms is suppressed."""
        s = _make_strategy(
            params={"sweep_tolerance_pct": 0.3, "confirmation_bars": 3, "cooldown_ms": 600_000},
            daily=_FakeDaily(high=1050.0, low=980.0),
        )

        # Generate first signal (sweep above 1050)
        ts = _feed_baseline(s, price=1040.0, count=6)

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=1051.5, volume=200, timestamp=ts))
        ts += 60_000

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        first_sig = s.on_tick(_tick(price=1048.0, volume=100, timestamp=ts))
        assert first_sig is not None
        ts += 60_000

        # Try another sweep within cooldown (less than 600_000 ms)
        # Reset detector history to simulate new sweep pattern
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=1051.5, volume=200, timestamp=ts))
        ts += 60_000

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        second_sig = s.on_tick(_tick(price=1048.0, volume=100, timestamp=ts))
        # Should be None because within cooldown
        assert second_sig is None

    def test_signal_after_cooldown_expires(self) -> None:
        """Signal allowed after cooldown_ms has passed."""
        cooldown_ms = 600_000
        s = _make_strategy(
            params={"sweep_tolerance_pct": 0.3, "confirmation_bars": 3, "cooldown_ms": cooldown_ms},
            daily=_FakeDaily(high=1050.0, low=980.0),
        )

        # Generate first signal
        ts = _feed_baseline(s, price=1040.0, count=6)

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=1051.5, volume=200, timestamp=ts))
        ts += 60_000

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        first_sig = s.on_tick(_tick(price=1048.0, volume=100, timestamp=ts))
        assert first_sig is not None
        ts += 60_000

        # Jump past cooldown
        ts += cooldown_ms + 1

        # Feed baseline bars ABOVE the prev_high level (1050) to prevent the old
        # sweep from re-triggering (no reversal if price is above the level).
        # Then drop back below to create a fresh sweep pattern.
        for i in range(6):
            s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
            s.on_tick(_tick(price=1055.0, volume=100, timestamp=ts))
            ts += 60_000

        # Transition: drop to below level (establishes new baseline below 1050)
        for i in range(4):
            s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
            s.on_tick(_tick(price=1040.0, volume=100, timestamp=ts))
            ts += 60_000

        # New sweep above prev_high
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=1051.5, volume=200, timestamp=ts))
        ts += 60_000

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        later_sig = s.on_tick(_tick(price=1048.0, volume=100, timestamp=ts))
        assert later_sig is not None


# ---------------------------------------------------------------------------
# Tests: CRISIS Regime -> Disabled
# ---------------------------------------------------------------------------


class TestCrisisDisable:
    def test_crisis_disables_strategy(self) -> None:
        """adjust_for_regime(CRISIS) sets _disabled = True."""
        s = _make_strategy()
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True

    def test_crisis_disabled_returns_none(self) -> None:
        """on_tick returns None when strategy is disabled."""
        s = _make_strategy(daily=_FakeDaily())
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.adjust_for_regime(MarketRegime.CRISIS)

        sig = s.on_tick(_tick(price=1040.0))
        assert sig is None

    def test_non_crisis_re_enables(self) -> None:
        """Switching from CRISIS to another regime re-enables the strategy."""
        s = _make_strategy()
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True

        s.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert s._disabled is False


# ---------------------------------------------------------------------------
# Tests: Regime Affinity Values
# ---------------------------------------------------------------------------


class TestRegimeAffinity:
    def test_low_vol_range_affinity_highest(self) -> None:
        """LOW_VOL_RANGE has highest affinity (1.2) -- sweeps thrive in ranges."""
        assert LiquiditySweepStrategy.regime_affinity[MarketRegime.LOW_VOL_RANGE] == 1.2

    def test_crisis_affinity_zero(self) -> None:
        """CRISIS affinity is 0.0."""
        assert LiquiditySweepStrategy.regime_affinity[MarketRegime.CRISIS] == 0.0

    def test_trending_affinity_low(self) -> None:
        """Trending regimes have low affinity (0.3) -- breakouts are real more often."""
        assert LiquiditySweepStrategy.regime_affinity[MarketRegime.TRENDING_UP] == 0.3
        assert LiquiditySweepStrategy.regime_affinity[MarketRegime.TRENDING_DOWN] == 0.3

    def test_high_vol_range_moderate(self) -> None:
        """HIGH_VOL_RANGE has moderate affinity (0.5)."""
        assert LiquiditySweepStrategy.regime_affinity[MarketRegime.HIGH_VOL_RANGE] == 0.5

    def test_all_regimes_covered(self) -> None:
        """All 5 MarketRegime values have an affinity entry."""
        for regime in MarketRegime:
            assert regime in LiquiditySweepStrategy.regime_affinity


# ---------------------------------------------------------------------------
# Tests: Stop Loss at Sweep Extreme
# ---------------------------------------------------------------------------


class TestStopLoss:
    def test_sell_stop_at_sweep_high(self) -> None:
        """SELL signal stop is at the sweep extreme (wick high)."""
        s = _make_strategy(daily=_FakeDaily(high=1050.0, low=980.0))

        ts = _feed_baseline(s, price=1040.0, count=6)

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=1051.5, volume=200, timestamp=ts))
        ts += 60_000

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        sig = s.on_tick(_tick(price=1048.0, volume=100, timestamp=ts))

        assert sig is not None
        # Stop should be at the sweep extreme (the wick high)
        assert sig.metadata["stop"] == sig.metadata["sweep_extreme"]
        assert sig.metadata["stop"] >= 1050.0

    def test_buy_stop_at_sweep_low(self) -> None:
        """BUY signal stop is at the sweep extreme (wick low)."""
        s = _make_strategy(daily=_FakeDaily(high=1050.0, low=980.0))

        ts = _feed_baseline(s, price=990.0, count=6)

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=978.5, volume=200, timestamp=ts))
        ts += 60_000

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        sig = s.on_tick(_tick(price=982.0, volume=100, timestamp=ts))

        assert sig is not None
        assert sig.metadata["stop"] == sig.metadata["sweep_extreme"]
        assert sig.metadata["stop"] <= 980.0


# ---------------------------------------------------------------------------
# Tests: Regime Adjustments
# ---------------------------------------------------------------------------


class TestRegimeAdjustments:
    def test_high_vol_tightens_tolerance(self) -> None:
        """HIGH_VOL_RANGE tightens sweep tolerance by 30%."""
        s = _make_strategy(params={"sweep_tolerance_pct": 0.3, "confirmation_bars": 3})
        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)
        assert s._sweep_tolerance_pct < 0.3
        assert abs(s._sweep_tolerance_pct - 0.3 * 0.7) < 0.001

    def test_low_vol_widens_tolerance(self) -> None:
        """LOW_VOL_RANGE widens sweep tolerance by 20%."""
        s = _make_strategy(params={"sweep_tolerance_pct": 0.3, "confirmation_bars": 3})
        s.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)
        assert s._sweep_tolerance_pct > 0.3
        assert abs(s._sweep_tolerance_pct - 0.3 * 1.2) < 0.001

    def test_trending_restores_default(self) -> None:
        """TRENDING_UP restores default tolerance."""
        s = _make_strategy(params={"sweep_tolerance_pct": 0.3, "confirmation_bars": 3})
        s.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)
        s.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert abs(s._sweep_tolerance_pct - 0.3) < 0.001


# ---------------------------------------------------------------------------
# Tests: Registry & Metadata
# ---------------------------------------------------------------------------


class TestRegistryAndMetadata:
    def test_registered_in_strategy_registry(self) -> None:
        """liquidity_sweep is in the STRATEGY_REGISTRY."""
        assert "liquidity_sweep" in STRATEGY_REGISTRY

    def test_strategy_name_and_version(self) -> None:
        """Strategy has correct name and version."""
        s = LiquiditySweepStrategy()
        assert s.name == "liquidity_sweep"
        assert s.version == "1.0.0"


# ---------------------------------------------------------------------------
# Tests: on_stop Cleanup
# ---------------------------------------------------------------------------


class TestOnStop:
    def test_on_stop_clears_state(self) -> None:
        """on_stop clears all internal state."""
        s = _make_strategy(daily=_FakeDaily())
        s._indicator_state = {"atr_14": 5.0}

        # Feed some ticks to build state
        _feed_baseline(s, price=1040.0, count=3)
        s._last_signal_at[_SYM] = _T_START

        s.on_stop()

        assert len(s._last_signal_at) == 0
        assert len(s._daily_levels_set) == 0


# ---------------------------------------------------------------------------
# Tests: Confidence Calculation
# ---------------------------------------------------------------------------


class TestConfidence:
    def test_confidence_based_on_level_strength(self) -> None:
        """Signal confidence is 0.5 + level.strength * 0.4, clamped to [0, 1]."""
        s = _make_strategy(daily=_FakeDaily(high=1050.0, low=980.0))

        ts = _feed_baseline(s, price=1040.0, count=6)

        # Sweep prev_high (strength=0.9) -> confidence = 0.5 + 0.9*0.4 = 0.86
        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        s.on_tick(_tick(price=1051.5, volume=200, timestamp=ts))
        ts += 60_000

        s._indicator_state = {"atr_14": 5.0, "volume_ratio": 1.5}
        sig = s.on_tick(_tick(price=1048.0, volume=100, timestamp=ts))

        assert sig is not None
        expected_confidence = min(1.0, 0.5 + 0.9 * 0.4)
        assert abs(sig.confidence - expected_confidence) < 0.01

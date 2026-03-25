"""Tests for AscendingTriangleStrategy.

Covers:
  1. Pattern detected + breakout above resistance + volume > 1.5 -> BUY signal
  2. No pattern -> no signal
  3. Breakout without sufficient volume -> no signal
  4. Cooldown respected
  5. CRISIS regime -> disabled
  6. Regime affinity values correct
  7. Confidence below threshold -> no signal
  8. HIGH_VOL regime raises min_confidence
  9. Pattern invalidated after signal (one-shot)
  10. Strategy registered in STRATEGY_REGISTRY
  11. on_stop clears state
"""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.ascending_triangle import AscendingTriangleStrategy
from chetak_strategies.indicators.pattern_detector import AscendingTrianglePattern
from chetak_strategies.regime import MarketRegime

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_at",
        name="Test AT",
        strategy_type="ascending_triangle",
        symbols=["NSE:RELIANCE"],
        params=params or {},
    )


def _tick(
    symbol: str = "NSE:RELIANCE",
    price: float = 105.0,
    volume: int = 1000,
    timestamp: int = 1_000_000,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=timestamp,
        price=price,
        volume=volume,
    )


def _pattern(
    resistance: float = 100.0,
    confidence: float = 0.75,
    support_levels: tuple[float, ...] = (90.0, 92.0, 94.0),
    breakout_target: float = 110.0,
    touch_count: int = 3,
    trendline_slope: float = 0.1,
) -> AscendingTrianglePattern:
    return AscendingTrianglePattern(
        resistance_level=resistance,
        support_levels=support_levels,
        touch_count=touch_count,
        confidence=confidence,
        breakout_target=breakout_target,
        trendline_slope=trendline_slope,
    )


def _indicators(
    volume_ratio: float = 2.0,
    atr: float = 2.0,
) -> dict:
    return {
        "volume_ratio": volume_ratio,
        "atr_14": atr,
        "rsi_14": 55.0,
        "ema_9": 98.0,
    }


# ---------------------------------------------------------------------------
# BUY signal tests
# ---------------------------------------------------------------------------

class TestAscendingTriangleBuy:
    def test_buy_on_breakout_with_volume(self) -> None:
        """BUY when price breaks above resistance + volume_ratio > 1.5."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())

        # Inject active pattern and indicators
        s._active_patterns["NSE:RELIANCE"] = _pattern(
            resistance=100.0, confidence=0.75
        )
        s._indicator_state = _indicators(volume_ratio=2.0)

        signal = s.on_tick(_tick(price=101.0, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 101.0
        assert signal.confidence == 0.75
        assert signal.metadata["pattern"] == "ascending_triangle"
        assert signal.metadata["resistance"] == 100.0
        assert signal.metadata["touch_count"] == 3
        assert signal.metadata["volume_ratio"] == 2.0
        assert signal.metadata["target"] == 110.0
        assert signal.metadata["stop"] == 94.0  # last support level
        assert signal.metadata["trendline_slope"] == 0.1
        assert signal.strategy_id == "test_at"

    def test_buy_includes_atr_in_metadata(self) -> None:
        """ATR is passed through to signal metadata."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s._active_patterns["NSE:RELIANCE"] = _pattern()
        s._indicator_state = _indicators(volume_ratio=2.0, atr=3.5)

        signal = s.on_tick(_tick(price=101.0))
        assert signal is not None
        assert signal.metadata["atr"] == 3.5


# ---------------------------------------------------------------------------
# No-signal tests
# ---------------------------------------------------------------------------

class TestAscendingTriangleNoSignal:
    def test_no_pattern_no_signal(self) -> None:
        """No signal when no pattern has been detected."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s._indicator_state = _indicators(volume_ratio=2.0)

        assert s.on_tick(_tick(price=101.0)) is None

    def test_breakout_without_volume_no_signal(self) -> None:
        """No signal when volume_ratio is below threshold."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s._active_patterns["NSE:RELIANCE"] = _pattern(resistance=100.0)
        s._indicator_state = _indicators(volume_ratio=1.0)  # Below 1.5

        assert s.on_tick(_tick(price=101.0)) is None

    def test_price_below_resistance_no_signal(self) -> None:
        """No signal when price is at or below resistance."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s._active_patterns["NSE:RELIANCE"] = _pattern(resistance=100.0)
        s._indicator_state = _indicators(volume_ratio=2.0)

        assert s.on_tick(_tick(price=100.0)) is None
        assert s.on_tick(_tick(price=99.0)) is None

    def test_low_confidence_no_signal(self) -> None:
        """No signal when pattern confidence is below threshold."""
        s = AscendingTriangleStrategy()
        s.on_start(_config({"min_confidence": 0.5}))
        s._active_patterns["NSE:RELIANCE"] = _pattern(confidence=0.3)
        s._indicator_state = _indicators(volume_ratio=2.0)

        assert s.on_tick(_tick(price=101.0)) is None

    def test_missing_volume_ratio_no_signal(self) -> None:
        """No signal when volume_ratio indicator is not available."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s._active_patterns["NSE:RELIANCE"] = _pattern(resistance=100.0)
        s._indicator_state = {"atr_14": 2.0}  # No volume_ratio

        assert s.on_tick(_tick(price=101.0)) is None

    def test_no_indicators_no_signal(self) -> None:
        """No signal when no indicators are available."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s._active_patterns["NSE:RELIANCE"] = _pattern()
        s._indicator_state = {}

        assert s.on_tick(_tick(price=101.0)) is None


# ---------------------------------------------------------------------------
# Cooldown tests
# ---------------------------------------------------------------------------

class TestAscendingTriangleCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        """Second signal within cooldown window is suppressed."""
        s = AscendingTriangleStrategy()
        s.on_start(_config({"cooldown_ms": 600_000}))  # 10 min
        s._indicator_state = _indicators(volume_ratio=2.0)

        # First signal fires
        s._active_patterns["NSE:RELIANCE"] = _pattern(resistance=100.0)
        sig1 = s.on_tick(_tick(price=101.0, timestamp=1_000_000))
        assert sig1 is not None

        # Pattern was invalidated after signal, so re-inject
        s._active_patterns["NSE:RELIANCE"] = _pattern(resistance=100.0)

        # Within cooldown (100ms later) -> suppressed
        sig2 = s.on_tick(_tick(price=102.0, timestamp=1_100_000))
        assert sig2 is None

    def test_signal_after_cooldown_fires(self) -> None:
        """Signal after cooldown period fires successfully."""
        s = AscendingTriangleStrategy()
        s.on_start(_config({"cooldown_ms": 600_000}))
        s._indicator_state = _indicators(volume_ratio=2.0)

        # First signal
        s._active_patterns["NSE:RELIANCE"] = _pattern(resistance=100.0)
        sig1 = s.on_tick(_tick(price=101.0, timestamp=1_000_000))
        assert sig1 is not None

        # Re-inject pattern, after cooldown (700_000ms later)
        s._active_patterns["NSE:RELIANCE"] = _pattern(resistance=100.0)
        sig2 = s.on_tick(_tick(price=102.0, timestamp=1_700_000))
        assert sig2 is not None


# ---------------------------------------------------------------------------
# Pattern invalidation tests
# ---------------------------------------------------------------------------

class TestPatternInvalidation:
    def test_pattern_removed_after_signal(self) -> None:
        """Pattern is one-shot: removed from _active_patterns after signal."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s._active_patterns["NSE:RELIANCE"] = _pattern(resistance=100.0)
        s._indicator_state = _indicators(volume_ratio=2.0)

        signal = s.on_tick(_tick(price=101.0))
        assert signal is not None

        # Pattern should be gone
        assert "NSE:RELIANCE" not in s._active_patterns


# ---------------------------------------------------------------------------
# Regime tests
# ---------------------------------------------------------------------------

class TestAscendingTriangleRegime:
    def test_regime_affinity_values(self) -> None:
        """Verify all regime affinity values match specification."""
        expected = {
            MarketRegime.TRENDING_UP: 1.0,
            MarketRegime.LOW_VOL_RANGE: 0.8,
            MarketRegime.HIGH_VOL_RANGE: 0.5,
            MarketRegime.TRENDING_DOWN: 0.2,
            MarketRegime.CRISIS: 0.0,
        }
        for regime, val in expected.items():
            assert AscendingTriangleStrategy.regime_affinity[regime] == val, (
                f"regime_affinity[{regime}] = "
                f"{AscendingTriangleStrategy.regime_affinity[regime]}, "
                f"expected {val}"
            )

    def test_crisis_disables_strategy(self) -> None:
        """CRISIS regime disables the strategy entirely."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS, hurst=0.5)
        assert s._disabled is True

        # on_tick returns None even with valid pattern + indicators
        s._active_patterns["NSE:RELIANCE"] = _pattern()
        s._indicator_state = _indicators(volume_ratio=2.0)
        assert s.on_tick(_tick(price=101.0)) is None

    def test_trending_up_not_disabled(self) -> None:
        """TRENDING_UP re-enables strategy after CRISIS."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())
        s.adjust_for_regime(MarketRegime.CRISIS, hurst=0.5)
        assert s._disabled is True

        s.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.5)
        assert s._disabled is False

    def test_high_vol_raises_confidence_threshold(self) -> None:
        """HIGH_VOL_RANGE raises min_confidence to at least 0.7."""
        s = AscendingTriangleStrategy()
        s.on_start(_config({"min_confidence": 0.5}))
        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE, hurst=0.5)
        assert s._min_confidence >= 0.7

    def test_high_vol_raises_volume_threshold(self) -> None:
        """HIGH_VOL_RANGE increases volume threshold by 1.3x."""
        s = AscendingTriangleStrategy()
        s.on_start(_config({"volume_threshold": 1.5}))
        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE, hurst=0.5)
        assert s._volume_threshold > 1.5

    def test_trending_down_raises_confidence(self) -> None:
        """TRENDING_DOWN raises min_confidence to at least 0.65."""
        s = AscendingTriangleStrategy()
        s.on_start(_config({"min_confidence": 0.5}))
        s.adjust_for_regime(MarketRegime.TRENDING_DOWN, hurst=0.5)
        assert s._min_confidence >= 0.65

    def test_trending_up_restores_defaults(self) -> None:
        """TRENDING_UP restores default confidence/volume thresholds."""
        s = AscendingTriangleStrategy()
        s.on_start(_config({"min_confidence": 0.5, "volume_threshold": 1.5}))

        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE, hurst=0.5)
        assert s._min_confidence >= 0.7  # Raised

        s.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.5)
        assert s._min_confidence == 0.5  # Restored
        assert s._volume_threshold == 1.5  # Restored


# ---------------------------------------------------------------------------
# Registration test
# ---------------------------------------------------------------------------

class TestAscendingTriangleRegistration:
    def test_registered_in_registry(self) -> None:
        """Strategy is registered as 'ascending_triangle'."""
        from chetak_strategies.registry import get_strategy

        cls = get_strategy("ascending_triangle")
        assert cls is AscendingTriangleStrategy

    def test_name_and_version(self) -> None:
        """Strategy name and version are set correctly."""
        assert AscendingTriangleStrategy.name == "ascending_triangle"
        assert AscendingTriangleStrategy.version == "1.0.0"


# ---------------------------------------------------------------------------
# on_stop cleanup test
# ---------------------------------------------------------------------------

class TestAscendingTriangleOnStop:
    def test_on_stop_clears_state(self) -> None:
        """on_stop clears all internal state."""
        s = AscendingTriangleStrategy()
        s.on_start(_config())

        # Populate some state
        s._active_patterns["NSE:RELIANCE"] = _pattern()
        s._last_signal_at["NSE:RELIANCE"] = 1000
        s._candle_accumulators["NSE:RELIANCE"] = s._get_accumulator("NSE:RELIANCE")

        s.on_stop()

        assert len(s._active_patterns) == 0
        assert len(s._last_signal_at) == 0
        assert len(s._candle_accumulators) == 0

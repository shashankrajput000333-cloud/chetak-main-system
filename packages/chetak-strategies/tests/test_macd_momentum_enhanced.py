"""Tests for MACD Momentum Strategy v2.0 enhancements.

Covers:
  - Backward compatibility (default config = identical to v1.0 behavior)
  - ATR-based dynamic stop/target (use_atr_stops)
  - Triple EMA trend filter (use_triple_ema_filter)
  - Combined features (ATR stops + triple EMA)
  - Regime adjustment with enhancement params
"""
from __future__ import annotations

import pytest

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType
from chetak_strategies.builtin.macd_momentum import MACDMomentumStrategy
from chetak_strategies.regime import MarketRegime

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_BASE_TS = 1_710_000_000_000  # arbitrary epoch-ms


def _make_config(
    params: dict | None = None,
    strategy_id: str = "test_macd",
) -> StrategyConfig:
    return StrategyConfig(
        strategy_id=strategy_id,
        name="MACD Test",
        strategy_type="macd_momentum",
        symbols=["NSE:RELIANCE"],
        params=params or {},
    )


def _make_tick(
    symbol: str = "NSE:RELIANCE",
    price: float = 2500.0,
    volume: int = 10_000,
    ts_offset_ms: int = 0,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=_BASE_TS + ts_offset_ms,
        price=price,
        volume=volume,
    )


def _setup_strategy(params: dict | None = None) -> MACDMomentumStrategy:
    """Create strategy and call on_start with given params."""
    s = MACDMomentumStrategy()
    s.on_start(_make_config(params))
    return s


def _force_crossover_buy(
    strategy: MACDMomentumStrategy,
    indicators: dict,
    tick: NormalizedTick,
) -> None:
    """Set internal state so next tick with macd_above=True triggers BUY crossover."""
    # First tick: set prev_macd_above = False (MACD below signal)
    below_indicators = {**indicators, "macd": -1.0, "macd_signal": 1.0, "macd_histogram": -2.0}
    strategy._indicator_state = below_indicators
    strategy.on_tick(tick)


def _force_crossover_sell(
    strategy: MACDMomentumStrategy,
    indicators: dict,
    tick: NormalizedTick,
) -> None:
    """Set internal state so next tick with macd_above=False triggers SELL crossover."""
    # First tick: set prev_macd_above = True (MACD above signal)
    above_indicators = {**indicators, "macd": 1.0, "macd_signal": -1.0, "macd_histogram": 2.0}
    strategy._indicator_state = above_indicators
    strategy.on_tick(tick)


# ---------------------------------------------------------------------------
# Base indicators dict used by most tests
# ---------------------------------------------------------------------------

_INDICATORS_BASE: dict = {
    "macd": 0.5,
    "macd_signal": -0.5,
    "macd_histogram": 1.0,
    "volume_ratio": 1.5,
    "ema_9": 2520.0,
    "ema_21": 2500.0,
    "sma_50": 2480.0,
    "atr_14": 25.0,
}


# ===========================================================================
# 1. Backward Compatibility
# ===========================================================================

class TestBackwardCompatibility:
    """Default config (no new params) produces same signals as v1.0."""

    def test_buy_signal_default_config(self) -> None:
        """BUY crossover with default params works unchanged."""
        s = _setup_strategy()
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        # Prime with MACD below signal
        _force_crossover_buy(s, _INDICATORS_BASE, tick1)

        # Now trigger crossover (macd > signal)
        s._indicator_state = {**_INDICATORS_BASE}
        signal = s.on_tick(tick2)

        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        # No ATR stop/target keys in metadata (feature off by default)
        assert "stop_loss" not in signal.metadata
        assert "take_profit" not in signal.metadata
        # Original MACD metadata still present
        assert "macd" in signal.metadata
        assert "histogram" in signal.metadata
        assert "volume_ratio" in signal.metadata

    def test_sell_signal_default_config(self) -> None:
        """SELL crossover with default params works unchanged."""
        s = _setup_strategy()
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        _force_crossover_sell(s, _INDICATORS_BASE, tick1)

        sell_indicators = {
            **_INDICATORS_BASE,
            "macd": -0.5,
            "macd_signal": 0.5,
            "macd_histogram": -1.0,
        }
        s._indicator_state = sell_indicators
        signal = s.on_tick(tick2)

        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert "stop_loss" not in signal.metadata
        assert "take_profit" not in signal.metadata

    def test_version_bumped(self) -> None:
        """Strategy version should reflect the enhancement."""
        s = MACDMomentumStrategy()
        assert s.version == "2.0.0"


# ===========================================================================
# 2. ATR-Based Stops
# ===========================================================================

class TestATRStops:
    """ATR-based stop_loss / take_profit in signal metadata."""

    def test_buy_signal_has_atr_stops(self) -> None:
        """With use_atr_stops=True, BUY signal includes stop_loss and take_profit."""
        s = _setup_strategy({"use_atr_stops": True, "atr_stop_mult": 2.0, "atr_target_mult": 3.0})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(price=2500.0, ts_offset_ms=400_000)

        _force_crossover_buy(s, _INDICATORS_BASE, tick1)

        s._indicator_state = {**_INDICATORS_BASE}
        signal = s.on_tick(tick2)

        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        # ATR = 25.0, stop_mult = 2.0, target_mult = 3.0
        assert signal.metadata["stop_loss"] == pytest.approx(2500.0 - 2.0 * 25.0)
        assert signal.metadata["take_profit"] == pytest.approx(2500.0 + 3.0 * 25.0)

    def test_sell_signal_has_atr_stops(self) -> None:
        """With use_atr_stops=True, SELL signal has inverted stop/target."""
        s = _setup_strategy({"use_atr_stops": True, "atr_stop_mult": 2.0, "atr_target_mult": 3.0})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(price=2500.0, ts_offset_ms=400_000)

        _force_crossover_sell(s, _INDICATORS_BASE, tick1)

        sell_indicators = {
            **_INDICATORS_BASE,
            "macd": -0.5,
            "macd_signal": 0.5,
            "macd_histogram": -1.0,
            # EMA filter would block SELL unless we align: ema_9 < ema_21
            "ema_9": 2480.0,
            "ema_21": 2500.0,
            "sma_50": 2520.0,
        }
        s._indicator_state = sell_indicators
        signal = s.on_tick(tick2)

        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        # SELL: stop above, target below
        assert signal.metadata["stop_loss"] == pytest.approx(2500.0 + 2.0 * 25.0)
        assert signal.metadata["take_profit"] == pytest.approx(2500.0 - 3.0 * 25.0)

    def test_custom_atr_multipliers(self) -> None:
        """Custom multipliers propagate to metadata."""
        s = _setup_strategy({"use_atr_stops": True, "atr_stop_mult": 1.5, "atr_target_mult": 4.0})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(price=1000.0, ts_offset_ms=400_000)

        indicators = {**_INDICATORS_BASE, "atr_14": 10.0}
        _force_crossover_buy(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        assert signal is not None
        assert signal.metadata["stop_loss"] == pytest.approx(1000.0 - 1.5 * 10.0)
        assert signal.metadata["take_profit"] == pytest.approx(1000.0 + 4.0 * 10.0)

    def test_atr_zero_fallback(self) -> None:
        """When ATR is 0, no stop_loss/take_profit even with feature on."""
        s = _setup_strategy({"use_atr_stops": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators_zero_atr = {**_INDICATORS_BASE, "atr_14": 0.0}
        _force_crossover_buy(s, indicators_zero_atr, tick1)

        s._indicator_state = indicators_zero_atr
        signal = s.on_tick(tick2)

        assert signal is not None
        assert "stop_loss" not in signal.metadata
        assert "take_profit" not in signal.metadata

    def test_atr_missing_fallback(self) -> None:
        """When atr_14 is absent from indicators, no stop/target."""
        s = _setup_strategy({"use_atr_stops": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators_no_atr = {k: v for k, v in _INDICATORS_BASE.items() if k != "atr_14"}
        _force_crossover_buy(s, indicators_no_atr, tick1)

        s._indicator_state = indicators_no_atr
        signal = s.on_tick(tick2)

        assert signal is not None
        assert "stop_loss" not in signal.metadata
        assert "take_profit" not in signal.metadata


# ===========================================================================
# 3. Triple EMA Trend Filter
# ===========================================================================

class TestTripleEMAFilter:
    """Triple EMA trend alignment filter."""

    def test_buy_allowed_aligned_emas(self) -> None:
        """BUY passes when ema_9 > ema_21 > sma_50 (bullish alignment)."""
        s = _setup_strategy({"use_triple_ema_filter": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators = {
            **_INDICATORS_BASE,
            "ema_9": 2520.0,
            "ema_21": 2500.0,
            "sma_50": 2480.0,
        }
        _force_crossover_buy(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        assert signal is not None
        assert signal.signal_type == SignalType.BUY

    def test_buy_blocked_ema9_below_ema21(self) -> None:
        """BUY blocked when ema_9 < ema_21 (bearish short-term)."""
        s = _setup_strategy({"use_triple_ema_filter": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators = {
            **_INDICATORS_BASE,
            "ema_9": 2490.0,   # ema_9 < ema_21 => blocked
            "ema_21": 2500.0,
            "sma_50": 2480.0,
        }
        _force_crossover_buy(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        assert signal is None

    def test_buy_blocked_ema21_below_sma50(self) -> None:
        """BUY blocked when ema_9 > ema_21 but ema_21 < sma_50."""
        s = _setup_strategy({"use_triple_ema_filter": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators = {
            **_INDICATORS_BASE,
            "ema_9": 2520.0,
            "ema_21": 2470.0,  # below sma_50
            "sma_50": 2480.0,
        }
        _force_crossover_buy(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        assert signal is None

    def test_sell_allowed_aligned_emas(self) -> None:
        """SELL passes when ema_9 < ema_21 < sma_50 (bearish alignment)."""
        s = _setup_strategy({"use_triple_ema_filter": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators = {
            **_INDICATORS_BASE,
            "macd": -0.5,
            "macd_signal": 0.5,
            "macd_histogram": -1.0,
            "ema_9": 2480.0,
            "ema_21": 2500.0,
            "sma_50": 2520.0,
        }
        _force_crossover_sell(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        assert signal is not None
        assert signal.signal_type == SignalType.SELL

    def test_sell_blocked_ema9_above_ema21(self) -> None:
        """SELL blocked when ema_9 > ema_21 (bullish short-term)."""
        s = _setup_strategy({"use_triple_ema_filter": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators = {
            **_INDICATORS_BASE,
            "macd": -0.5,
            "macd_signal": 0.5,
            "macd_histogram": -1.0,
            "ema_9": 2520.0,  # ema_9 > ema_21 => SELL blocked
            "ema_21": 2500.0,
            "sma_50": 2480.0,
        }
        _force_crossover_sell(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        assert signal is None

    def test_missing_sma50_partial_filter(self) -> None:
        """When sma_50 is missing, only ema_9 vs ema_21 is checked."""
        s = _setup_strategy({"use_triple_ema_filter": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators = {
            **_INDICATORS_BASE,
            "ema_9": 2520.0,
            "ema_21": 2500.0,
        }
        # Remove sma_50 entirely
        indicators.pop("sma_50", None)
        _force_crossover_buy(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        # ema_9 > ema_21, sma_50 missing => partial filter passes
        assert signal is not None
        assert signal.signal_type == SignalType.BUY

    def test_missing_emas_skip_filter(self) -> None:
        """When ema_9 or ema_21 is missing, filter is skipped entirely."""
        s = _setup_strategy({"use_triple_ema_filter": True})
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators = {**_INDICATORS_BASE}
        indicators.pop("ema_9", None)
        indicators.pop("ema_21", None)
        _force_crossover_buy(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        # Filter skipped due to missing data -- signal passes through
        assert signal is not None
        assert signal.signal_type == SignalType.BUY


# ===========================================================================
# 4. Combined Features
# ===========================================================================

class TestCombinedFeatures:
    """ATR stops + triple EMA filter together."""

    def test_filtered_signal_with_atr_stops(self) -> None:
        """Signal that passes EMA filter also gets ATR stop/target metadata."""
        s = _setup_strategy({
            "use_atr_stops": True,
            "atr_stop_mult": 2.0,
            "atr_target_mult": 3.0,
            "use_triple_ema_filter": True,
        })
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(price=2500.0, ts_offset_ms=400_000)

        indicators = {
            **_INDICATORS_BASE,
            "ema_9": 2520.0,
            "ema_21": 2500.0,
            "sma_50": 2480.0,
            "atr_14": 25.0,
        }
        _force_crossover_buy(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.metadata["stop_loss"] == pytest.approx(2500.0 - 50.0)
        assert signal.metadata["take_profit"] == pytest.approx(2500.0 + 75.0)
        assert "macd" in signal.metadata

    def test_ema_filter_blocks_despite_atr_stops(self) -> None:
        """EMA filter blocks signal; ATR stops never computed."""
        s = _setup_strategy({
            "use_atr_stops": True,
            "use_triple_ema_filter": True,
        })
        tick1 = _make_tick(ts_offset_ms=0)
        tick2 = _make_tick(ts_offset_ms=400_000)

        indicators = {
            **_INDICATORS_BASE,
            "ema_9": 2490.0,   # ema_9 < ema_21 => BUY blocked
            "ema_21": 2500.0,
        }
        _force_crossover_buy(s, indicators, tick1)

        s._indicator_state = indicators
        signal = s.on_tick(tick2)

        assert signal is None


# ===========================================================================
# 5. Regime Adjustment
# ===========================================================================

class TestRegimeAdjustment:
    """adjust_for_regime() with enhancement params."""

    def test_crisis_disables(self) -> None:
        """CRISIS regime sets _disabled = True."""
        s = _setup_strategy({"use_atr_stops": True, "use_triple_ema_filter": True})
        s.adjust_for_regime(MarketRegime.CRISIS)

        assert s._disabled is True

        # Tick returns None when disabled
        tick = _make_tick()
        s._indicator_state = _INDICATORS_BASE
        assert s.on_tick(tick) is None

    def test_high_vol_widens_atr_stops(self) -> None:
        """HIGH_VOL_RANGE regime increases atr_stop_mult and atr_target_mult by 50%."""
        s = _setup_strategy({
            "use_atr_stops": True,
            "atr_stop_mult": 2.0,
            "atr_target_mult": 3.0,
        })
        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)

        assert s._atr_stop_mult == pytest.approx(3.0)   # 2.0 * 1.5
        assert s._atr_target_mult == pytest.approx(4.5)  # 3.0 * 1.5

    def test_high_vol_no_effect_without_atr_stops(self) -> None:
        """HIGH_VOL_RANGE does not modify multipliers when use_atr_stops=False."""
        s = _setup_strategy({"atr_stop_mult": 2.0, "atr_target_mult": 3.0})
        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)

        # Multipliers stay at config defaults (use_atr_stops=False by default)
        assert s._atr_stop_mult == pytest.approx(2.0)
        assert s._atr_target_mult == pytest.approx(3.0)

    def test_trending_restores_atr_stops(self) -> None:
        """Switching from HIGH_VOL to TRENDING restores default multipliers."""
        s = _setup_strategy({
            "use_atr_stops": True,
            "atr_stop_mult": 2.0,
            "atr_target_mult": 3.0,
        })

        # First: HIGH_VOL widens
        s.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)
        assert s._atr_stop_mult == pytest.approx(3.0)

        # Then: TRENDING_UP restores
        s.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert s._atr_stop_mult == pytest.approx(2.0)
        assert s._atr_target_mult == pytest.approx(3.0)

    def test_low_vol_range_widens_periods(self) -> None:
        """LOW_VOL_RANGE still widens MACD periods (unchanged from v1)."""
        s = _setup_strategy()
        s.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)

        assert s._fast_period == 16
        assert s._slow_period == 34
        assert s._signal_period == 12

    def test_crisis_then_trending_re_enables(self) -> None:
        """Strategy re-enables after exiting CRISIS regime."""
        s = _setup_strategy()
        s.adjust_for_regime(MarketRegime.CRISIS)
        assert s._disabled is True

        s.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert s._disabled is False
        assert s._fast_period == 10
        assert s._slow_period == 22

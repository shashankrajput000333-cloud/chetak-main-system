"""Tests for LiquidityLevelDetector -- key level detection and sweep identification."""
from __future__ import annotations

from chetak_strategies.indicators.liquidity_levels import (
    KeyLevel,
    LiquidityLevelDetector,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_detector(
    sweep_tolerance_pct: float = 0.3,
    confirmation_bars: int = 3,
    round_number_interval: float = 50.0,
) -> LiquidityLevelDetector:
    return LiquidityLevelDetector(
        sweep_tolerance_pct=sweep_tolerance_pct,
        confirmation_bars=confirmation_bars,
        round_number_interval=round_number_interval,
    )


def _feed_bars(
    detector: LiquidityLevelDetector,
    symbol: str,
    bars: list[tuple[float, float, float, float]],
) -> None:
    """Feed a sequence of (price, high, low, volume) bars into the detector."""
    for price, high, low, volume in bars:
        detector.update(symbol, price, high, low, volume)


# ---------------------------------------------------------------------------
# Tests: Daily Level Setting
# ---------------------------------------------------------------------------


class TestSetDailyLevels:
    def test_stores_prev_high_low_and_open(self) -> None:
        """set_daily_levels stores all three level types."""
        d = _make_detector()
        d.set_daily_levels("NSE:RELIANCE", prev_high=1050.0, prev_low=980.0, daily_open=1010.0)

        levels = d._key_levels["NSE:RELIANCE"]
        types = {lvl.level_type for lvl in levels}
        assert "prev_high" in types
        assert "prev_low" in types
        assert "daily_open" in types
        assert len(levels) == 3

    def test_prev_high_strength_is_high(self) -> None:
        """prev_high and prev_low have strength 0.9."""
        d = _make_detector()
        d.set_daily_levels("NSE:RELIANCE", prev_high=1050.0, prev_low=980.0)

        for lvl in d._key_levels["NSE:RELIANCE"]:
            if lvl.level_type in ("prev_high", "prev_low"):
                assert lvl.strength == 0.9

    def test_daily_open_strength_is_moderate(self) -> None:
        """daily_open has strength 0.7."""
        d = _make_detector()
        d.set_daily_levels("NSE:RELIANCE", daily_open=1010.0)

        lvl = d._key_levels["NSE:RELIANCE"][0]
        assert lvl.level_type == "daily_open"
        assert lvl.strength == 0.7

    def test_skips_none_and_zero_levels(self) -> None:
        """None and zero values are not stored as levels."""
        d = _make_detector()
        d.set_daily_levels("NSE:RELIANCE", prev_high=None, prev_low=0.0, daily_open=1010.0)

        levels = d._key_levels["NSE:RELIANCE"]
        assert len(levels) == 1
        assert levels[0].level_type == "daily_open"


# ---------------------------------------------------------------------------
# Tests: Sweep Detection -- Sweep Above (SELL setup)
# ---------------------------------------------------------------------------


class TestSweepAbove:
    def test_sweep_above_prev_high_generates_sell(self) -> None:
        """Price pierces above prev_high by <0.3%, then returns below -> SELL sweep."""
        d = _make_detector(sweep_tolerance_pct=0.3, confirmation_bars=3)
        sym = "NSE:RELIANCE"
        d.set_daily_levels(sym, prev_high=1000.0)

        # Build enough history: price below level
        baseline_bars = [(990.0, 990.0, 990.0, 100.0)] * 5
        _feed_bars(d, sym, baseline_bars)

        # Sweep bar: high pierces above 1000 by 0.2% (1002), volume spike
        d.update(sym, price=1001.0, high=1002.0, low=999.0, volume=200.0)

        # Reversal bar: price back below 1000
        d.update(sym, price=998.0, high=999.0, low=997.0, volume=100.0)

        sweep = d.detect_sweep(sym)
        assert sweep is not None
        assert sweep.entry_direction == "SELL"
        assert sweep.sweep_direction == "above"
        assert sweep.sweep_extreme == 1002.0
        assert sweep.reversal_confirmed is True
        assert sweep.level.level_type == "prev_high"

    def test_no_sweep_when_breakout_exceeds_tolerance(self) -> None:
        """Price breaks above by >0.3% (real breakout) -> no sweep."""
        d = _make_detector(sweep_tolerance_pct=0.3, confirmation_bars=3)
        sym = "NSE:RELIANCE"
        d.set_daily_levels(sym, prev_high=1000.0)

        baseline_bars = [(990.0, 990.0, 990.0, 100.0)] * 5
        _feed_bars(d, sym, baseline_bars)

        # Price breaks through by 0.5% (too far for a sweep)
        d.update(sym, price=1004.0, high=1005.0, low=999.0, volume=200.0)
        d.update(sym, price=998.0, high=999.0, low=997.0, volume=100.0)

        sweep = d.detect_sweep(sym)
        assert sweep is None


# ---------------------------------------------------------------------------
# Tests: Sweep Detection -- Sweep Below (BUY setup)
# ---------------------------------------------------------------------------


class TestSweepBelow:
    def test_sweep_below_prev_low_generates_buy(self) -> None:
        """Price pierces below prev_low by <0.3%, then returns above -> BUY sweep."""
        d = _make_detector(sweep_tolerance_pct=0.3, confirmation_bars=3)
        sym = "NSE:RELIANCE"
        d.set_daily_levels(sym, prev_low=1000.0)

        # Build history: price above level
        baseline_bars = [(1010.0, 1010.0, 1010.0, 100.0)] * 5
        _feed_bars(d, sym, baseline_bars)

        # Sweep bar: low pierces below 1000 by 0.2% (998), volume spike
        d.update(sym, price=999.0, high=1001.0, low=998.0, volume=200.0)

        # Reversal bar: price back above 1000
        d.update(sym, price=1002.0, high=1003.0, low=1001.0, volume=100.0)

        sweep = d.detect_sweep(sym)
        assert sweep is not None
        assert sweep.entry_direction == "BUY"
        assert sweep.sweep_direction == "below"
        assert sweep.sweep_extreme == 998.0
        assert sweep.reversal_confirmed is True
        assert sweep.level.level_type == "prev_low"


# ---------------------------------------------------------------------------
# Tests: No Sweep -- Reversal Not Confirmed
# ---------------------------------------------------------------------------


class TestNoReversalConfirmation:
    def test_no_sweep_when_price_stays_beyond_level(self) -> None:
        """Price pierces above and stays above -> no reversal -> no sweep above."""
        d = _make_detector(sweep_tolerance_pct=0.3, confirmation_bars=3)
        sym = "NSE:RELIANCE"
        d.set_daily_levels(sym, prev_high=1000.0)

        # Baseline bars above the level (so no sweep-below is possible)
        baseline_bars = [(1005.0, 1005.0, 1005.0, 100.0)] * 5
        _feed_bars(d, sym, baseline_bars)

        # Price pierces above by 0.2% and stays there (no reversal back below)
        # low stays at 1000.5 (above level) to prevent sweep-below detection
        d.update(sym, price=1001.5, high=1002.0, low=1000.5, volume=200.0)
        d.update(sym, price=1001.5, high=1002.5, low=1001.0, volume=100.0)

        sweep = d.detect_sweep(sym)
        assert sweep is None


# ---------------------------------------------------------------------------
# Tests: Round Number Levels
# ---------------------------------------------------------------------------


class TestRoundNumberLevels:
    def test_round_levels_added_near_price(self) -> None:
        """Round levels at nearest 50/100 multiples are added near current price."""
        d = _make_detector(round_number_interval=50.0)
        sym = "NSE:RELIANCE"
        d._key_levels[sym] = []  # Start with no levels

        # Price near 1050 -- should add 1050 (round_50) and 1000/1100 (round_100)
        d.update(sym, price=1048.0, high=1048.0, low=1048.0, volume=100.0)

        round_levels = [
            lvl for lvl in d._key_levels[sym]
            if lvl.level_type in ("round_50", "round_100")
        ]
        round_prices = {lvl.price for lvl in round_levels}
        # 1050 is within 5% of 1048
        assert 1050.0 in round_prices

    def test_round_levels_have_lower_strength(self) -> None:
        """Round number levels have strength 0.5."""
        d = _make_detector(round_number_interval=50.0)
        sym = "NSE:RELIANCE"
        d._key_levels[sym] = []

        d.update(sym, price=1048.0, high=1048.0, low=1048.0, volume=100.0)

        for lvl in d._key_levels[sym]:
            if lvl.level_type in ("round_50", "round_100"):
                assert lvl.strength == 0.5


# ---------------------------------------------------------------------------
# Tests: Volume Filter
# ---------------------------------------------------------------------------


class TestVolumeFilter:
    def test_no_sweep_without_volume_spike(self) -> None:
        """Sweep bar without volume > 1.3x average -> no detection."""
        d = _make_detector(sweep_tolerance_pct=0.3, confirmation_bars=3)
        sym = "NSE:RELIANCE"
        d.set_daily_levels(sym, prev_high=1000.0)

        # Build history with consistent volume of 100
        baseline_bars = [(990.0, 990.0, 990.0, 100.0)] * 5
        _feed_bars(d, sym, baseline_bars)

        # Sweep bar: pierce above but with LOW volume (80 < 100 * 1.3 = 130)
        d.update(sym, price=1001.0, high=1002.0, low=999.0, volume=80.0)

        # Reversal bar
        d.update(sym, price=998.0, high=999.0, low=997.0, volume=100.0)

        sweep = d.detect_sweep(sym)
        assert sweep is None

    def test_sweep_detected_with_zero_avg_volume(self) -> None:
        """When avg_volume is 0, volume filter is skipped (allow sweep)."""
        d = _make_detector(sweep_tolerance_pct=0.3, confirmation_bars=3)
        sym = "NSE:RELIANCE"
        d.set_daily_levels(sym, prev_high=1000.0)

        # Build history with zero volume
        baseline_bars = [(990.0, 990.0, 990.0, 0.0)] * 5
        _feed_bars(d, sym, baseline_bars)

        # Sweep bar with zero volume
        d.update(sym, price=1001.0, high=1002.0, low=999.0, volume=0.0)

        # Reversal bar
        d.update(sym, price=998.0, high=999.0, low=997.0, volume=0.0)

        sweep = d.detect_sweep(sym)
        assert sweep is not None
        assert sweep.entry_direction == "SELL"


# ---------------------------------------------------------------------------
# Tests: Insufficient History
# ---------------------------------------------------------------------------


class TestInsufficientHistory:
    def test_no_sweep_with_too_few_bars(self) -> None:
        """detect_sweep returns None when there are fewer than confirmation_bars+2."""
        d = _make_detector(confirmation_bars=5)
        sym = "NSE:RELIANCE"
        d.set_daily_levels(sym, prev_high=1000.0)

        # Only 3 bars -- need at least 5+2=7
        for i in range(3):
            d.update(sym, price=990.0 + i, high=990.0 + i, low=990.0 + i, volume=100.0)

        assert d.detect_sweep(sym) is None

    def test_no_sweep_without_levels(self) -> None:
        """detect_sweep returns None when no key levels are set."""
        d = _make_detector()
        sym = "NSE:RELIANCE"

        for i in range(10):
            d.update(sym, price=990.0 + i, high=990.0 + i, low=990.0 + i, volume=100.0)

        # No daily levels set (only round levels may exist)
        # Clear key levels to test the guard
        d._key_levels.pop(sym, None)
        assert d.detect_sweep(sym) is None


# ---------------------------------------------------------------------------
# Tests: Best Sweep Selection
# ---------------------------------------------------------------------------


class TestBestSweepSelection:
    def test_higher_strength_level_wins(self) -> None:
        """When two levels are swept, the higher-strength one is returned."""
        d = _make_detector(sweep_tolerance_pct=0.3, confirmation_bars=3)
        sym = "NSE:RELIANCE"

        # Set both prev_high (0.9 strength) and daily_open (0.7 strength) at same price area
        d._key_levels[sym] = [
            KeyLevel(price=1000.0, level_type="prev_high", strength=0.9),
            KeyLevel(price=1001.0, level_type="daily_open", strength=0.7),
        ]

        # Build history
        baseline_bars = [(990.0, 990.0, 990.0, 100.0)] * 5
        _feed_bars(d, sym, baseline_bars)

        # Sweep both levels
        d.update(sym, price=1001.5, high=1002.5, low=999.0, volume=200.0)
        d.update(sym, price=998.0, high=999.0, low=997.0, volume=100.0)

        sweep = d.detect_sweep(sym)
        assert sweep is not None
        # prev_high (0.9) should win over daily_open (0.7)
        assert sweep.level.strength == 0.9


# ---------------------------------------------------------------------------
# Tests: Clear State
# ---------------------------------------------------------------------------


class TestClearState:
    def test_clear_single_symbol(self) -> None:
        """clear(symbol) removes only that symbol's state."""
        d = _make_detector()
        d.set_daily_levels("A", prev_high=100.0)
        d.set_daily_levels("B", prev_high=200.0)
        d.update("A", 99.0, 99.0, 99.0, 100.0)
        d.update("B", 199.0, 199.0, 199.0, 100.0)

        d.clear("A")
        assert "A" not in d._key_levels
        assert "A" not in d._price_history
        assert "B" in d._key_levels
        assert "B" in d._price_history

    def test_clear_all(self) -> None:
        """clear() removes all symbols."""
        d = _make_detector()
        d.set_daily_levels("A", prev_high=100.0)
        d.set_daily_levels("B", prev_high=200.0)

        d.clear()
        assert len(d._key_levels) == 0

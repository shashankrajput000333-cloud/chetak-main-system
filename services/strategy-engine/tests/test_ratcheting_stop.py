"""Tests for ATR ratcheting mode in TrailingStopManager.

Covers:
  - Basic ratcheting behavior (trail tightens as profit grows)
  - Ratchet-never-loosens invariant
  - Short position ratcheting (mirror logic)
  - ATR=0 fallback to percentage-based trail
  - Backward compatibility (ratcheting=False identical to existing)
  - Custom ratchet levels
  - Edge cases (zero profit, negative profit, very large profit)
  - reset_symbol clears ratchet state
  - Metadata enrichment on stop-hit signal
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.models import NormalizedTick, OrderSide, Position, SignalType
from src.positions.trailing_stop import StopConfig, TrailingStopManager

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _pos(
    symbol: str = "NSE:RELIANCE",
    side: OrderSide = OrderSide.BUY,
    entry: float = 100.0,
    qty: int = 10,
    trailing_stop: float = 0.0,
) -> Position:
    """Create a test Position with the given parameters."""
    p = Position(strategy_id="test", symbol=symbol, side=side)
    p.current_qty = qty
    p.avg_entry_price = Decimal(str(entry))
    p.trailing_stop = trailing_stop
    return p


def _tick(symbol: str = "NSE:RELIANCE", price: float = 100.0) -> NormalizedTick:
    return NormalizedTick(symbol=symbol, timestamp=1000, price=price, volume=100)


def _ratchet_cfg(
    ratchet_levels: tuple[tuple[float, float], ...] | None = None,
) -> StopConfig:
    """Create a StopConfig with ratcheting enabled."""
    kwargs: dict = {"ratcheting": True}
    if ratchet_levels is not None:
        kwargs["ratchet_levels"] = ratchet_levels
    return StopConfig(**kwargs)


# ---------------------------------------------------------------------------
# Basic ratcheting behavior
# ---------------------------------------------------------------------------

class TestRatchetingBasicLong:
    """Verify trail tightens as profit grows for long positions."""

    def test_initial_loose_trail(self) -> None:
        """At entry price (0 profit), trail uses loosest level (3x ATR)."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        tsm.update(pos, _tick(price=100.0), atr=atr)

        # Trail distance = 3.0 * 2.0 = 6.0 => stop at 94.0
        assert pos.trailing_stop == pytest.approx(94.0)

    def test_tightens_at_1x_atr_profit(self) -> None:
        """After 1x ATR profit, trail tightens to 2x ATR."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # Move price to 102 (1x ATR profit)
        tsm.update(pos, _tick(price=102.0), atr=atr)

        # Trail distance = 2.0 * 2.0 = 4.0 => stop at 98.0
        assert pos.trailing_stop == pytest.approx(98.0)

    def test_tightens_at_2x_atr_profit(self) -> None:
        """After 2x ATR profit, trail tightens to 1.5x ATR."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # Move price to 104 (2x ATR profit)
        tsm.update(pos, _tick(price=104.0), atr=atr)

        # Trail distance = 1.5 * 2.0 = 3.0 => stop at 101.0
        assert pos.trailing_stop == pytest.approx(101.0)

    def test_progressive_tightening(self) -> None:
        """Walk price through all ratchet levels and verify stops only move up."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # Step 1: At entry (0 ATR profit) -> 3x trail -> stop at 94
        tsm.update(pos, _tick(price=100.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(94.0)

        # Step 2: 1x ATR profit (102) -> 2x trail -> stop at 98
        tsm.update(pos, _tick(price=102.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(98.0)

        # Step 3: 2x ATR profit (104) -> 1.5x trail -> stop at 101
        tsm.update(pos, _tick(price=104.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(101.0)

    def test_stop_never_moves_down(self) -> None:
        """Stop level never decreases even as price moves higher then back."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # Price at 104 (2x ATR) -> stop at 101
        tsm.update(pos, _tick(price=104.0), atr=atr)
        stop_at_104 = pos.trailing_stop
        assert stop_at_104 == pytest.approx(101.0)

        # Price drops to 102 -> stop should NOT decrease
        tsm.update(pos, _tick(price=102.0), atr=atr)
        assert pos.trailing_stop >= stop_at_104


# ---------------------------------------------------------------------------
# Ratchet never loosens
# ---------------------------------------------------------------------------

class TestRatchetNeverLoosens:
    """Once the trail multiplier tightens, it never loosens."""

    def test_mult_stays_tight_after_profit_drop(self) -> None:
        """After reaching 2x ATR profit (1.5x trail), if price drops back
        to 1.5x ATR, trail should still use 1.5x (NOT revert to 2x)."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # Reach 2x ATR profit -> 1.5x trail locked
        tsm.update(pos, _tick(price=104.0), atr=atr)
        stop_at_peak = pos.trailing_stop
        assert stop_at_peak == pytest.approx(101.0)

        # Price drops to 103 (1.5x ATR profit) ->
        # Without ratchet: trail_mult would be 2.0
        # With ratchet: trail_mult stays at 1.5
        tsm.update(pos, _tick(price=103.0), atr=atr)
        # new_stop = 103 - 1.5*2 = 100.0, but existing stop is 101.0
        # stop should still be 101.0 (never moves down)
        assert pos.trailing_stop == pytest.approx(stop_at_peak)

    def test_mult_stays_tight_on_fresh_high(self) -> None:
        """Even if price makes a new high after pullback, the tighter
        multiplier is used."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # Reach 2x ATR profit -> 1.5x trail locked
        tsm.update(pos, _tick(price=104.0), atr=atr)
        assert tsm._tightest_mult["NSE:RELIANCE"] == pytest.approx(1.5)

        # New high at 106 (3x ATR profit) -> mult still 1.5
        tsm.update(pos, _tick(price=106.0), atr=atr)
        # stop = 106 - 1.5*2 = 103
        assert pos.trailing_stop == pytest.approx(103.0)
        # Tightest is still 1.5 (not looking up levels beyond 2x)
        assert tsm._tightest_mult["NSE:RELIANCE"] == pytest.approx(1.5)


# ---------------------------------------------------------------------------
# Short position ratcheting
# ---------------------------------------------------------------------------

class TestRatchetingShort:
    """Mirror logic for short positions (profit = entry - price)."""

    def test_short_initial_loose_trail(self) -> None:
        """At entry price (0 profit), trail uses loosest level (3x ATR)."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, side=OrderSide.SELL, trailing_stop=0.0)
        atr = 2.0

        tsm.update(pos, _tick(price=100.0), atr=atr)

        # Trail distance = 3.0 * 2.0 = 6.0 => stop at 106.0
        assert pos.trailing_stop == pytest.approx(106.0)

    def test_short_tightens_at_1x_atr_profit(self) -> None:
        """Short: price drops 1x ATR below entry -> trail tightens to 2x."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, side=OrderSide.SELL, trailing_stop=0.0)
        atr = 2.0

        # Price drops to 98 (1x ATR profit for short)
        tsm.update(pos, _tick(price=98.0), atr=atr)

        # Trail distance = 2.0 * 2.0 = 4.0 => stop at 102.0
        assert pos.trailing_stop == pytest.approx(102.0)

    def test_short_tightens_at_2x_atr_profit(self) -> None:
        """Short: price drops 2x ATR below entry -> trail tightens to 1.5x."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, side=OrderSide.SELL, trailing_stop=0.0)
        atr = 2.0

        # Price drops to 96 (2x ATR profit for short)
        tsm.update(pos, _tick(price=96.0), atr=atr)

        # Trail distance = 1.5 * 2.0 = 3.0 => stop at 99.0
        assert pos.trailing_stop == pytest.approx(99.0)

    def test_short_stop_never_moves_up(self) -> None:
        """Short stop level never increases once set."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, side=OrderSide.SELL, trailing_stop=0.0)
        atr = 2.0

        # Price at 96 (2x ATR profit) -> stop at 99.0
        tsm.update(pos, _tick(price=96.0), atr=atr)
        stop_at_low = pos.trailing_stop
        assert stop_at_low == pytest.approx(99.0)

        # Price bounces to 98 (1x ATR profit) -> stop should NOT increase
        tsm.update(pos, _tick(price=98.0), atr=atr)
        assert pos.trailing_stop <= stop_at_low

    def test_short_ratchet_never_loosens(self) -> None:
        """After reaching tight trail level, multiplier stays even if
        price bounces unfavorably."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, side=OrderSide.SELL, trailing_stop=0.0)
        atr = 2.0

        # Reach 2x ATR profit -> 1.5x trail locked
        tsm.update(pos, _tick(price=96.0), atr=atr)
        assert tsm._tightest_mult["NSE:RELIANCE"] == pytest.approx(1.5)

        # Price bounces up to 97 -> mult still 1.5
        tsm.update(pos, _tick(price=97.0), atr=atr)
        assert tsm._tightest_mult["NSE:RELIANCE"] == pytest.approx(1.5)


# ---------------------------------------------------------------------------
# ATR=0 fallback
# ---------------------------------------------------------------------------

class TestATRZeroFallback:
    """When ATR=0, ratcheting mode should fall back to percentage trail."""

    def test_ratcheting_with_zero_atr_uses_pct(self) -> None:
        """ratcheting=True but atr=0 -> falls through to pct-based trail."""
        cfg = StopConfig(ratcheting=True, trail_pct=2.0)
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)

        tsm.update(pos, _tick(price=100.0), atr=0.0)

        # Falls through ratcheting (atr <= 0) and atr_multiplier (0),
        # uses pct: 100 * (2.0/100) = 2.0 -> stop at 98.0
        assert pos.trailing_stop == pytest.approx(98.0)

    def test_ratcheting_with_no_atr_arg_uses_pct(self) -> None:
        """ratcheting=True but atr not provided -> defaults to 0.0 -> pct."""
        cfg = StopConfig(ratcheting=True, trail_pct=1.5)
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)

        tsm.update(pos, _tick(price=100.0))  # no atr arg

        # pct: 100 * (1.5/100) = 1.5 -> stop at 98.5
        assert pos.trailing_stop == pytest.approx(98.5)


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------

class TestBackwardCompatibility:
    """ratcheting=False (default) produces identical behavior to old code."""

    def test_default_config_uses_pct_trail(self) -> None:
        """Default StopConfig with no ratcheting uses percentage trail."""
        tsm = TrailingStopManager(StopConfig())
        pos = _pos(entry=100.0, trailing_stop=0.0)

        tsm.update(pos, _tick(price=100.0))

        # trail_pct=1.5 -> 100 * 0.015 = 1.5 -> stop at 98.5
        assert pos.trailing_stop == pytest.approx(98.5)

    def test_default_config_ignores_ratchet_levels(self) -> None:
        """Even if atr is passed, ratcheting=False uses fixed atr_multiplier."""
        cfg = StopConfig(atr_multiplier=2.5)
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)

        tsm.update(pos, _tick(price=100.0), atr=3.0)

        # Fixed: 2.5 * 3.0 = 7.5 -> stop at 92.5
        assert pos.trailing_stop == pytest.approx(92.5)

    def test_default_config_no_ratchet_state(self) -> None:
        """No ratchet state accumulated when ratcheting=False."""
        tsm = TrailingStopManager(StopConfig())
        pos = _pos(entry=100.0, trailing_stop=0.0)

        tsm.update(pos, _tick(price=110.0), atr=2.0)

        assert len(tsm._tightest_mult) == 0

    def test_ratcheting_false_is_default(self) -> None:
        """StopConfig() defaults to ratcheting=False."""
        cfg = StopConfig()
        assert cfg.ratcheting is False


# ---------------------------------------------------------------------------
# Custom ratchet levels
# ---------------------------------------------------------------------------

class TestCustomRatchetLevels:
    """Non-default ratchet_levels tuple should work correctly."""

    def test_single_level(self) -> None:
        """A single ratchet level means constant trail multiplier."""
        cfg = StopConfig(ratcheting=True, ratchet_levels=((0.0, 2.0),))
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        tsm.update(pos, _tick(price=100.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(96.0)  # 100 - 2*2

        tsm.update(pos, _tick(price=104.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(100.0)  # 104 - 2*2

    def test_many_levels(self) -> None:
        """Five ratchet levels with granular tightening."""
        levels = (
            (4.0, 0.5),   # 4x ATR profit -> very tight
            (3.0, 1.0),
            (2.0, 1.5),
            (1.0, 2.0),
            (0.0, 3.0),
        )
        cfg = StopConfig(ratcheting=True, ratchet_levels=levels)
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # At entry -> 3x trail
        tsm.update(pos, _tick(price=100.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(94.0)

        # 4x ATR profit (108) -> 0.5x trail -> stop = 108 - 1 = 107
        tsm.update(pos, _tick(price=108.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(107.0)

    def test_inverted_threshold_order_still_works(self) -> None:
        """If levels are sorted ascending (user mistake), the first match
        will be too loose but the ratchet still prevents loosening."""
        # Ascending order (wrong, but should not crash)
        levels = (
            (0.0, 3.0),  # matches everything first
            (1.0, 2.0),
            (2.0, 1.5),
        )
        cfg = StopConfig(ratcheting=True, ratchet_levels=levels)
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # At 2x ATR profit, first match is (0.0, 3.0) since profit >= 0
        # So trail_mult = 3.0, stop = 104 - 6 = 98
        tsm.update(pos, _tick(price=104.0), atr=atr)
        # It will get 3.0 (the loosest) but won't crash
        assert pos.trailing_stop == pytest.approx(98.0)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Edge: zero profit, negative profit, very large profit."""

    def test_zero_profit(self) -> None:
        """Price equals entry -> 0 ATR profit -> loosest level."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        tsm.update(pos, _tick(price=100.0), atr=atr)
        # profit_atr = 0 >= 0.0 -> trail_mult = 3.0
        assert pos.trailing_stop == pytest.approx(94.0)

    def test_negative_profit_losing_trade(self) -> None:
        """Price below entry (losing long) -> profit < 0 -> loosest level."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        tsm.update(pos, _tick(price=97.0), atr=atr)
        # profit_atr = (97-100)/2 = -1.5 < 0 -> no threshold matches
        # -> fallback to loosest: ratchet_levels[-1][1] = 3.0
        assert pos.trailing_stop == pytest.approx(91.0)  # 97 - 6

    def test_very_large_profit(self) -> None:
        """Profit far beyond highest threshold -> tightest level used."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # 10x ATR profit (120) -> first match (2.0, 1.5)
        tsm.update(pos, _tick(price=120.0), atr=atr)
        # trail = 1.5 * 2.0 = 3.0 -> stop = 117.0
        assert pos.trailing_stop == pytest.approx(117.0)

    def test_decimal_entry_price_boundary(self) -> None:
        """Verify Decimal -> float conversion works at computation boundary."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=2456.75, trailing_stop=0.0)
        atr = 25.0

        tsm.update(pos, _tick(price=2506.75), atr=atr)
        # profit_atr = (2506.75 - 2456.75) / 25 = 2.0 -> mult = 1.5
        # trail = 1.5 * 25 = 37.5 -> stop = 2506.75 - 37.5 = 2469.25
        assert pos.trailing_stop == pytest.approx(2469.25)

    def test_stop_hit_triggers_signal(self) -> None:
        """Ratcheting mode still emits exit signal when stop is hit."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # Set up stop at 94 (entry, 3x trail)
        tsm.update(pos, _tick(price=100.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(94.0)

        # Price drops to 93 -> below stop
        signal = tsm.update(pos, _tick(price=93.0), atr=atr)
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.metadata["reason"] == "trailing_stop"

    def test_short_stop_hit_triggers_signal(self) -> None:
        """Short ratcheting emits BUY signal when stop hit."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, side=OrderSide.SELL, trailing_stop=0.0)
        atr = 2.0

        # Set up stop at 106 (entry, 3x trail)
        tsm.update(pos, _tick(price=100.0), atr=atr)
        assert pos.trailing_stop == pytest.approx(106.0)

        # Price rises to 107 -> above stop
        signal = tsm.update(pos, _tick(price=107.0), atr=atr)
        assert signal is not None
        assert signal.signal_type == SignalType.BUY


# ---------------------------------------------------------------------------
# reset_symbol
# ---------------------------------------------------------------------------

class TestResetSymbol:
    """Verify reset_symbol clears ratchet state for re-entry."""

    def test_reset_clears_tightest_mult(self) -> None:
        """After reset, ratchet starts fresh for the symbol."""
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, trailing_stop=0.0)
        atr = 2.0

        # Tighten to 1.5x
        tsm.update(pos, _tick(price=104.0), atr=atr)
        assert tsm._tightest_mult.get("NSE:RELIANCE") == pytest.approx(1.5)

        # Reset
        tsm.reset_symbol("NSE:RELIANCE")
        assert "NSE:RELIANCE" not in tsm._tightest_mult

        # New position starts fresh at loosest level
        pos2 = _pos(entry=200.0, trailing_stop=0.0)
        tsm.update(pos2, _tick(price=200.0), atr=atr)
        # 3.0x trail (loosest, since no ratchet history)
        assert pos2.trailing_stop == pytest.approx(194.0)
        assert tsm._tightest_mult["NSE:RELIANCE"] == pytest.approx(3.0)

    def test_reset_nonexistent_symbol_is_noop(self) -> None:
        """Resetting a symbol with no state does not raise."""
        tsm = TrailingStopManager(_ratchet_cfg())
        tsm.reset_symbol("NSE:DOES_NOT_EXIST")  # should not raise


# ---------------------------------------------------------------------------
# Multi-symbol isolation
# ---------------------------------------------------------------------------

class TestMultiSymbolIsolation:
    """Ratchet state is per-symbol; one symbol tightening does not
    affect another."""

    def test_symbols_have_independent_ratchet_state(self) -> None:
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        atr = 2.0

        pos_a = _pos(symbol="NSE:A", entry=100.0, trailing_stop=0.0)
        pos_b = _pos(symbol="NSE:B", entry=100.0, trailing_stop=0.0)

        # A reaches 2x ATR profit -> 1.5x trail
        tsm.update(pos_a, _tick(symbol="NSE:A", price=104.0), atr=atr)
        assert tsm._tightest_mult["NSE:A"] == pytest.approx(1.5)

        # B at entry -> 3.0x trail (independent)
        tsm.update(pos_b, _tick(symbol="NSE:B", price=100.0), atr=atr)
        assert tsm._tightest_mult["NSE:B"] == pytest.approx(3.0)

        # A's state unchanged
        assert tsm._tightest_mult["NSE:A"] == pytest.approx(1.5)


# ---------------------------------------------------------------------------
# Zero quantity guard
# ---------------------------------------------------------------------------

class TestZeroQuantityGuard:
    """update() with qty=0 returns None immediately."""

    def test_zero_qty_returns_none(self) -> None:
        cfg = _ratchet_cfg()
        tsm = TrailingStopManager(cfg)
        pos = _pos(entry=100.0, qty=0)

        result = tsm.update(pos, _tick(price=50.0), atr=2.0)
        assert result is None
        # No ratchet state created
        assert len(tsm._tightest_mult) == 0

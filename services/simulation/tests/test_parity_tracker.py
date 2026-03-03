"""Tests for ParityTracker — backtest-vs-live fill comparison."""
from __future__ import annotations

from src.parity.tracker import ParityFill, ParityTracker


def _make_fill(
    strategy_id: str = "strat_1",
    symbol: str = "NSE:RELIANCE-EQ",
    side: str = "buy",
    quantity: int = 100,
    fill_price: float = 2500.0,
    backtest_price: float | None = None,
    signal_timestamp: int = 1_000_000,
    fill_timestamp: int = 1_000_100,
) -> ParityFill:
    return ParityFill(
        strategy_id=strategy_id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        fill_price=fill_price,
        backtest_price=backtest_price,
        signal_timestamp=signal_timestamp,
        fill_timestamp=fill_timestamp,
    )


class TestParityTracker:
    """ParityTracker.compute_parity unit tests."""

    def test_exact_match_all_fills_matched(self) -> None:
        """Identical live and backtest fills -> 100% match, 0 slippage."""
        tracker = ParityTracker()
        ts = 1_700_000_000_000  # epoch ms

        live = [
            _make_fill(fill_price=100.0, backtest_price=100.0, signal_timestamp=ts, fill_timestamp=ts + 50),
            _make_fill(fill_price=200.0, backtest_price=200.0, signal_timestamp=ts + 1000, fill_timestamp=ts + 1050),
        ]
        bt = [
            _make_fill(fill_price=100.0, signal_timestamp=ts, fill_timestamp=ts + 50),
            _make_fill(fill_price=200.0, signal_timestamp=ts + 1000, fill_timestamp=ts + 1050),
        ]

        report = tracker.compute_parity(live, bt, match_window_ms=5000)

        assert report.signal_match_pct == 100.0
        assert report.fill_price_slippage_bps == 0.0
        assert report.missed_trades == 0
        assert report.extra_trades == 0
        assert report.total_live_fills == 2
        assert report.total_backtest_fills == 2
        assert report.pnl_divergence_pct == 0.0

    def test_slippage_divergence(self) -> None:
        """Live fills with different prices -> non-zero slippage_bps."""
        tracker = ParityTracker()
        ts = 1_700_000_000_000

        # Live fill at 101.0, backtest at 100.0 -> 100 bps slippage
        live = [
            _make_fill(fill_price=101.0, backtest_price=100.0, signal_timestamp=ts, fill_timestamp=ts + 50),
        ]
        bt = [
            _make_fill(fill_price=100.0, signal_timestamp=ts, fill_timestamp=ts + 50),
        ]

        report = tracker.compute_parity(live, bt, match_window_ms=5000)

        assert report.signal_match_pct == 100.0
        assert report.fill_price_slippage_bps > 0
        # 1% slippage = 100 bps
        assert abs(report.fill_price_slippage_bps - 100.0) < 0.01
        assert report.missed_trades == 0
        assert report.extra_trades == 0

    def test_missed_trades(self) -> None:
        """Backtest has 3 fills, live has 2 -> 1 missed trade."""
        tracker = ParityTracker()
        ts = 1_700_000_000_000

        live = [
            _make_fill(fill_price=100.0, signal_timestamp=ts, fill_timestamp=ts + 50),
            _make_fill(fill_price=200.0, signal_timestamp=ts + 2000, fill_timestamp=ts + 2050),
        ]
        bt = [
            _make_fill(fill_price=100.0, signal_timestamp=ts, fill_timestamp=ts + 50),
            _make_fill(fill_price=150.0, signal_timestamp=ts + 1000, fill_timestamp=ts + 1050),
            _make_fill(fill_price=200.0, signal_timestamp=ts + 2000, fill_timestamp=ts + 2050),
        ]

        report = tracker.compute_parity(live, bt, match_window_ms=5000)

        assert report.missed_trades == 1
        assert report.extra_trades == 0
        assert report.total_live_fills == 2
        assert report.total_backtest_fills == 3
        # 2 out of 3 backtest fills matched
        assert abs(report.signal_match_pct - (2 / 3 * 100)) < 0.1

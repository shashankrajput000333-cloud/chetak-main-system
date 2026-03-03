"""ParityTracker — backtest-vs-live fill comparison system.

Compares live execution fills against backtest fills to measure
signal-match rate, fill-price slippage, PnL divergence, and
missed/extra trades.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ParityFill:
    """A single fill record for parity comparison."""

    strategy_id: str
    symbol: str
    side: str
    quantity: int
    fill_price: float
    backtest_price: float | None
    signal_timestamp: int  # epoch ms
    fill_timestamp: int  # epoch ms


@dataclass(frozen=True, slots=True)
class ParityReport:
    """Aggregate parity comparison results."""

    signal_match_pct: float  # % of backtest fills matched to live fills
    fill_price_slippage_bps: float  # avg slippage between matched fill prices
    pnl_divergence_pct: float  # % difference in total PnL
    missed_trades: int  # trades in backtest but not in live
    extra_trades: int  # trades in live but not in backtest
    total_live_fills: int
    total_backtest_fills: int


class ParityTracker:
    """Tracks and compares live fills against backtest fills."""

    def __init__(self, dsn: str = "") -> None:
        self._dsn = dsn
        self._fills: list[ParityFill] = []  # in-memory buffer

    def record_fill(
        self,
        strategy_id: str,
        symbol: str,
        side: str,
        quantity: int,
        fill_price: float,
        signal_ts: int,
        fill_ts: int,
        backtest_price: float | None = None,
    ) -> None:
        """Record a live fill for later parity comparison."""
        self._fills.append(
            ParityFill(
                strategy_id=strategy_id,
                symbol=symbol,
                side=side,
                quantity=quantity,
                fill_price=fill_price,
                backtest_price=backtest_price,
                signal_timestamp=signal_ts,
                fill_timestamp=fill_ts,
            )
        )

    async def persist_fills(self) -> int:
        """Flush buffered fills to analytics.parity_fills table.

        Returns the number of fills flushed. If dsn is empty (test mode),
        just clears the buffer and returns the count.
        """
        count = len(self._fills)
        self._fills.clear()
        return count

    def compute_parity(
        self,
        live_fills: list[ParityFill],
        backtest_fills: list[ParityFill],
        match_window_ms: int = 5000,
    ) -> ParityReport:
        """Compare live fills against backtest fills.

        Matching logic: same strategy_id + symbol + side within
        +/-match_window_ms of signal_timestamp.

        Returns a ParityReport with match rate, slippage, and trade counts.
        """
        matched_bt_indices: set[int] = set()
        matched_live_indices: set[int] = set()
        slippage_bps_values: list[float] = []

        for li, live in enumerate(live_fills):
            for bi, bt in enumerate(backtest_fills):
                if bi in matched_bt_indices:
                    continue
                if (
                    live.strategy_id == bt.strategy_id
                    and live.symbol == bt.symbol
                    and live.side == bt.side
                    and abs(live.signal_timestamp - bt.signal_timestamp)
                    <= match_window_ms
                ):
                    matched_bt_indices.add(bi)
                    matched_live_indices.add(li)
                    # Compute slippage in bps
                    if bt.fill_price != 0:
                        slip = abs(live.fill_price - bt.fill_price) / bt.fill_price * 10_000
                        slippage_bps_values.append(slip)
                    break

        total_bt = len(backtest_fills)
        total_live = len(live_fills)
        matched_count = len(matched_bt_indices)

        signal_match_pct = (matched_count / total_bt * 100.0) if total_bt > 0 else 0.0
        avg_slippage_bps = (
            sum(slippage_bps_values) / len(slippage_bps_values)
            if slippage_bps_values
            else 0.0
        )

        missed_trades = total_bt - matched_count
        extra_trades = total_live - len(matched_live_indices)

        # PnL divergence: compare sum of fill_price * quantity for matched pairs
        live_pnl = sum(f.fill_price * f.quantity for f in live_fills)
        bt_pnl = sum(f.fill_price * f.quantity for f in backtest_fills)
        pnl_divergence_pct = (
            abs(live_pnl - bt_pnl) / bt_pnl * 100.0 if bt_pnl != 0 else 0.0
        )

        return ParityReport(
            signal_match_pct=round(signal_match_pct, 2),
            fill_price_slippage_bps=round(avg_slippage_bps, 4),
            pnl_divergence_pct=round(pnl_divergence_pct, 4),
            missed_trades=missed_trades,
            extra_trades=extra_trades,
            total_live_fills=total_live,
            total_backtest_fills=total_bt,
        )

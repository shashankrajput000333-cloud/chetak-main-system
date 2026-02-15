"""Performance attribution -- P&L decomposition and analytics.

Provides multi-dimensional trade analytics:
  - P&L by strategy, symbol, time-of-day, day-of-week
  - Win rate, avg win/loss, expectancy per dimension
  - Monthly/weekly performance aggregates
  - Drawdown analysis with recovery periods
  - Risk-adjusted metrics per strategy
"""
from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(slots=True)
class TradeRecord:
    """Single trade for attribution analysis."""

    trade_id: str
    strategy_id: str
    symbol: str
    side: str
    quantity: int
    entry_price: float
    exit_price: float
    entry_time: datetime
    exit_time: datetime
    pnl: float
    fees: float
    sector: str = ""
    broker: str = ""


@dataclass
class DimensionMetrics:
    """Performance metrics for a single dimension slice."""

    dimension: str  # e.g. "strategy:ema_crossover" or "symbol:RELIANCE"
    total_pnl: float = 0.0
    trade_count: int = 0
    win_count: int = 0
    loss_count: int = 0
    win_rate: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    expectancy: float = 0.0  # avg PnL per trade
    profit_factor: float = 0.0
    max_win: float = 0.0
    max_loss: float = 0.0
    sharpe: float = 0.0
    total_fees: float = 0.0


@dataclass
class PeriodPerformance:
    """Performance metrics for a time period."""

    period: str  # e.g. "2025-01", "2025-W05"
    total_pnl: float = 0.0
    trade_count: int = 0
    win_rate: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe: float = 0.0


@dataclass
class AttributionReport:
    """Complete performance attribution report."""

    # By strategy
    by_strategy: list[DimensionMetrics] = field(default_factory=list)
    # By symbol
    by_symbol: list[DimensionMetrics] = field(default_factory=list)
    # By time of day (hour buckets)
    by_hour: list[DimensionMetrics] = field(default_factory=list)
    # By day of week
    by_day_of_week: list[DimensionMetrics] = field(default_factory=list)
    # By sector
    by_sector: list[DimensionMetrics] = field(default_factory=list)
    # By broker
    by_broker: list[DimensionMetrics] = field(default_factory=list)
    # Monthly performance
    monthly: list[PeriodPerformance] = field(default_factory=list)
    # Weekly performance
    weekly: list[PeriodPerformance] = field(default_factory=list)
    # Overall
    total_pnl: float = 0.0
    total_trades: int = 0
    overall_win_rate: float = 0.0
    overall_sharpe: float = 0.0
    overall_max_dd: float = 0.0


class PerformanceAttributionEngine:
    """Compute multi-dimensional performance attribution.

    Usage::

        engine = PerformanceAttributionEngine()
        engine.add_trades(trades)
        report = engine.generate_report()
    """

    def __init__(self) -> None:
        self._trades: list[TradeRecord] = []

    def add_trades(self, trades: list[TradeRecord]) -> None:
        self._trades.extend(trades)

    def clear(self) -> None:
        self._trades.clear()

    def generate_report(self) -> AttributionReport:
        """Generate complete attribution report."""
        if not self._trades:
            return AttributionReport()

        report = AttributionReport()
        report.total_trades = len(self._trades)
        report.total_pnl = round(sum(t.pnl for t in self._trades), 2)

        wins = [t for t in self._trades if t.pnl > 0]
        report.overall_win_rate = round(len(wins) / len(self._trades) * 100, 2)

        # By strategy
        report.by_strategy = self._group_metrics(lambda t: f"strategy:{t.strategy_id}")
        # By symbol
        report.by_symbol = self._group_metrics(lambda t: f"symbol:{t.symbol}")
        # By hour
        report.by_hour = self._group_metrics(
            lambda t: f"hour:{t.entry_time.astimezone(IST).hour:02d}:00"
        )
        # By day of week
        day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        report.by_day_of_week = self._group_metrics(
            lambda t: f"day:{day_names[t.entry_time.astimezone(IST).weekday()]}"
        )
        # By sector
        report.by_sector = self._group_metrics(
            lambda t: f"sector:{t.sector or 'Unknown'}"
        )
        # By broker
        report.by_broker = self._group_metrics(
            lambda t: f"broker:{t.broker or 'Unknown'}"
        )

        # Monthly
        report.monthly = self._period_metrics(lambda t: t.entry_time.strftime("%Y-%m"))
        # Weekly
        report.weekly = self._period_metrics(
            lambda t: f"{t.entry_time.year}-W{t.entry_time.isocalendar()[1]:02d}"
        )

        # Overall Sharpe
        pnls = [t.pnl for t in self._trades]
        if len(pnls) > 1:
            mean_pnl = sum(pnls) / len(pnls)
            std_pnl = math.sqrt(sum((p - mean_pnl) ** 2 for p in pnls) / len(pnls))
            report.overall_sharpe = round(mean_pnl / std_pnl * math.sqrt(252) if std_pnl > 0 else 0, 3)

        return report

    def _group_metrics(self, key_fn) -> list[DimensionMetrics]:
        """Group trades by a key function and compute metrics per group."""
        groups: dict[str, list[TradeRecord]] = defaultdict(list)
        for trade in self._trades:
            groups[key_fn(trade)].append(trade)

        results = []
        for dim, trades in sorted(groups.items()):
            pnls = [t.pnl for t in trades]
            wins = [p for p in pnls if p > 0]
            losses = [p for p in pnls if p <= 0]

            gross_profit = sum(wins) if wins else 0
            gross_loss = abs(sum(losses)) if losses else 0

            avg_win = sum(wins) / len(wins) if wins else 0
            avg_loss = sum(losses) / len(losses) if losses else 0
            win_rate = len(wins) / len(pnls) * 100 if pnls else 0
            expectancy = sum(pnls) / len(pnls) if pnls else 0

            # Sharpe (annualized from per-trade)
            if len(pnls) > 1:
                mean_p = sum(pnls) / len(pnls)
                std_p = math.sqrt(sum((p - mean_p) ** 2 for p in pnls) / len(pnls))
                sharpe = mean_p / std_p * math.sqrt(min(252, len(pnls))) if std_p > 0 else 0
            else:
                sharpe = 0

            results.append(DimensionMetrics(
                dimension=dim,
                total_pnl=round(sum(pnls), 2),
                trade_count=len(trades),
                win_count=len(wins),
                loss_count=len(losses),
                win_rate=round(win_rate, 2),
                avg_win=round(avg_win, 2),
                avg_loss=round(avg_loss, 2),
                expectancy=round(expectancy, 2),
                profit_factor=round(gross_profit / gross_loss, 3) if gross_loss > 0 else float("inf"),
                max_win=round(max(pnls), 2) if pnls else 0,
                max_loss=round(min(pnls), 2) if pnls else 0,
                sharpe=round(sharpe, 3),
                total_fees=round(sum(t.fees for t in trades), 2),
            ))
        return results

    def _period_metrics(self, key_fn) -> list[PeriodPerformance]:
        """Group trades by time period and compute performance."""
        groups: dict[str, list[TradeRecord]] = defaultdict(list)
        for trade in self._trades:
            groups[key_fn(trade)].append(trade)

        results = []
        for period, trades in sorted(groups.items()):
            pnls = [t.pnl for t in trades]
            wins = [p for p in pnls if p > 0]
            win_rate = len(wins) / len(pnls) * 100 if pnls else 0

            # Running P&L for drawdown
            equity = [0.0]
            for p in pnls:
                equity.append(equity[-1] + p)
            peak = equity[0]
            max_dd = 0.0
            for val in equity:
                if val > peak:
                    peak = val
                dd = (peak - val) / max(abs(peak), 1) * 100
                max_dd = max(max_dd, dd)

            # Sharpe
            if len(pnls) > 1:
                mean_p = sum(pnls) / len(pnls)
                std_p = math.sqrt(sum((p - mean_p) ** 2 for p in pnls) / len(pnls))
                sharpe = mean_p / std_p * math.sqrt(min(252, len(pnls))) if std_p > 0 else 0
            else:
                sharpe = 0

            results.append(PeriodPerformance(
                period=period,
                total_pnl=round(sum(pnls), 2),
                trade_count=len(trades),
                win_rate=round(win_rate, 2),
                max_drawdown_pct=round(max_dd, 2),
                sharpe=round(sharpe, 3),
            ))
        return results

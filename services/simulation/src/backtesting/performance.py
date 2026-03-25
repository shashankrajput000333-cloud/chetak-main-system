"""Performance metrics -- Sharpe, drawdown, win rate, etc."""
from __future__ import annotations

from dataclasses import dataclass

from chetak_analytics_common import (
    consecutive_streaks,
    max_drawdown_pct,
    sharpe_ratio,
)
from chetak_analytics_common import (
    profit_factor as _profit_factor,
)


@dataclass(slots=True)
class PerformanceMetrics:
    total_return: float
    sharpe_ratio: float
    max_drawdown: float
    win_rate: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    avg_win: float
    avg_loss: float
    profit_factor: float
    max_consecutive_wins: int
    max_consecutive_losses: int

class PerformanceCalculator:
    """Calculate backtest performance metrics from trade history."""

    @staticmethod
    def calculate(trades: list[dict], equity_curve: list[float], risk_free_rate: float = 0.07) -> PerformanceMetrics:
        """Calculate all performance metrics.
        
        Args:
            trades: list of dicts with 'pnl' key
            equity_curve: list of portfolio values over time
            risk_free_rate: annual risk-free rate (default 6% for India)
        """
        if not trades:
            return PerformanceMetrics(
                total_return=0, sharpe_ratio=0, max_drawdown=0, win_rate=0,
                total_trades=0, winning_trades=0, losing_trades=0,
                avg_win=0, avg_loss=0, profit_factor=0,
                max_consecutive_wins=0, max_consecutive_losses=0,
            )

        pnls = [t.get("pnl", 0.0) for t in trades]
        winners = [p for p in pnls if p > 0]
        losers = [p for p in pnls if p < 0]

        wr = len(winners) / len(pnls) if pnls else 0
        total_return = sum(pnls)
        avg_win = sum(winners) / len(winners) if winners else 0
        avg_loss = sum(losers) / len(losers) if losers else 0

        gross_profit = sum(winners) if winners else 0
        gross_loss = abs(sum(losers)) if losers else 0
        pf = _profit_factor(gross_profit, gross_loss)

        # Sharpe from equity curve returns (population variance, India rf)
        if len(equity_curve) > 1:
            returns = [
                (equity_curve[i] - equity_curve[i - 1]) / equity_curve[i - 1]
                for i in range(1, len(equity_curve))
                if equity_curve[i - 1] != 0
            ]
            sharpe = sharpe_ratio(
                returns,
                risk_free_rate=risk_free_rate,
                periods_per_year=252,
                sample_variance=False,
            ) if returns else 0.0
        else:
            sharpe = 0.0

        max_dd = max_drawdown_pct(equity_curve)
        max_cons_wins, max_cons_losses = consecutive_streaks(pnls)

        return PerformanceMetrics(
            total_return=round(total_return, 2),
            sharpe_ratio=round(sharpe, 3),
            max_drawdown=round(max_dd, 2),
            win_rate=round(wr * 100, 2),
            total_trades=len(trades),
            winning_trades=len(winners),
            losing_trades=len(losers),
            avg_win=round(avg_win, 2),
            avg_loss=round(avg_loss, 2),
            profit_factor=round(pf, 3),
            max_consecutive_wins=max_cons_wins,
            max_consecutive_losses=max_cons_losses,
        )

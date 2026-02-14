"""Performance metrics -- Sharpe, drawdown, win rate, etc."""
from __future__ import annotations
import math
from dataclasses import dataclass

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
    def calculate(trades: list[dict], equity_curve: list[float], risk_free_rate: float = 0.06) -> PerformanceMetrics:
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
        
        # Win rate
        win_rate = len(winners) / len(pnls) if pnls else 0
        
        # Returns
        total_return = sum(pnls)
        avg_win = sum(winners) / len(winners) if winners else 0
        avg_loss = sum(losers) / len(losers) if losers else 0
        
        # Profit factor
        gross_profit = sum(winners) if winners else 0
        gross_loss = abs(sum(losers)) if losers else 0
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")
        
        # Sharpe ratio
        if len(equity_curve) > 1:
            returns = [(equity_curve[i] - equity_curve[i-1]) / equity_curve[i-1] 
                       for i in range(1, len(equity_curve)) if equity_curve[i-1] != 0]
            if returns:
                mean_ret = sum(returns) / len(returns)
                std_ret = math.sqrt(sum((r - mean_ret)**2 for r in returns) / len(returns))
                daily_rf = risk_free_rate / 252
                sharpe = (mean_ret - daily_rf) / std_ret * math.sqrt(252) if std_ret > 0 else 0
            else:
                sharpe = 0
        else:
            sharpe = 0
        
        # Max drawdown
        max_dd = 0
        peak = equity_curve[0] if equity_curve else 0
        for val in equity_curve:
            if val > peak:
                peak = val
            dd = (peak - val) / peak if peak > 0 else 0
            if dd > max_dd:
                max_dd = dd
        
        # Consecutive wins/losses
        max_cons_wins = max_cons_losses = 0
        cur_wins = cur_losses = 0
        for p in pnls:
            if p > 0:
                cur_wins += 1
                cur_losses = 0
            else:
                cur_losses += 1
                cur_wins = 0
            max_cons_wins = max(max_cons_wins, cur_wins)
            max_cons_losses = max(max_cons_losses, cur_losses)
        
        return PerformanceMetrics(
            total_return=round(total_return, 2),
            sharpe_ratio=round(sharpe, 3),
            max_drawdown=round(max_dd * 100, 2),
            win_rate=round(win_rate * 100, 2),
            total_trades=len(trades),
            winning_trades=len(winners),
            losing_trades=len(losers),
            avg_win=round(avg_win, 2),
            avg_loss=round(avg_loss, 2),
            profit_factor=round(profit_factor, 3),
            max_consecutive_wins=max_cons_wins,
            max_consecutive_losses=max_cons_losses,
        )

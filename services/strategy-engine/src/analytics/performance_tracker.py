"""Strategy Performance Tracker -- per-strategy, per-day analytics.

Computes and publishes:
  * Win rate, loss rate, avg win/loss size
  * Sharpe ratio (rolling 20-day)
  * Max drawdown (daily and cumulative)
  * P&L attribution (alpha vs market)
  * Signal accuracy (% signals -> profitable trades)

Publishes to Redis (frontend dashboard) and provides data for Kafka historical.
"""
from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field

from chetak_analytics_common import sharpe_ratio as _sharpe_ratio

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class TradeRecord:
    """Completed trade record for performance calculation."""
    strategy_id: str
    symbol: str
    side: str
    entry_price: float
    exit_price: float
    quantity: int
    entry_time: int  # epoch ms
    exit_time: int   # epoch ms
    pnl: float
    fees: float = 0.0

    @property
    def holding_time_sec(self) -> float:
        return (self.exit_time - self.entry_time) / 1000.0

    @property
    def return_pct(self) -> float:
        if self.entry_price <= 0:
            return 0.0
        if self.side == "BUY":
            return ((self.exit_price - self.entry_price) / self.entry_price) * 100
        return ((self.entry_price - self.exit_price) / self.entry_price) * 100

    @property
    def is_winner(self) -> bool:
        return self.pnl > 0


@dataclass(slots=True)
class StrategyPerformance:
    """Aggregated performance metrics for a single strategy."""
    strategy_id: str
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: float = 0.0
    total_fees: float = 0.0
    gross_profit: float = 0.0
    gross_loss: float = 0.0
    max_win: float = 0.0
    max_loss: float = 0.0
    peak_pnl: float = 0.0
    max_drawdown: float = 0.0
    total_signals: int = 0
    profitable_signals: int = 0
    # Rolling daily returns for Sharpe calculation
    daily_returns: deque[float] = field(default_factory=lambda: deque(maxlen=252))

    @property
    def win_rate(self) -> float:
        if self.total_trades == 0:
            return 0.0
        return self.winning_trades / self.total_trades

    @property
    def loss_rate(self) -> float:
        if self.total_trades == 0:
            return 0.0
        return self.losing_trades / self.total_trades

    @property
    def avg_win(self) -> float:
        if self.winning_trades == 0:
            return 0.0
        return self.gross_profit / self.winning_trades

    @property
    def avg_loss(self) -> float:
        if self.losing_trades == 0:
            return 0.0
        return self.gross_loss / self.losing_trades

    @property
    def profit_factor(self) -> float:
        if self.gross_loss == 0:
            return float("inf") if self.gross_profit > 0 else 0.0
        return self.gross_profit / self.gross_loss

    @property
    def expectancy(self) -> float:
        """Expected P&L per trade."""
        if self.total_trades == 0:
            return 0.0
        return self.total_pnl / self.total_trades

    @property
    def sharpe_ratio(self) -> float:
        """Annualized Sharpe ratio from daily returns (India 10Y G-Sec ~7%)."""
        return _sharpe_ratio(
            list(self.daily_returns),
            risk_free_rate=0.07,
            periods_per_year=252,
            sample_variance=True,
        )

    @property
    def signal_accuracy(self) -> float:
        if self.total_signals == 0:
            return 0.0
        return self.profitable_signals / self.total_signals

    @property
    def max_drawdown_pct(self) -> float:
        if self.peak_pnl <= 0:
            return 0.0
        return (self.max_drawdown / self.peak_pnl) * 100

    def to_dict(self) -> dict:
        return {
            "strategy_id": self.strategy_id,
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "win_rate": round(self.win_rate, 4),
            "avg_win": round(self.avg_win, 2),
            "avg_loss": round(self.avg_loss, 2),
            "profit_factor": round(self.profit_factor, 2),
            "expectancy": round(self.expectancy, 2),
            "total_pnl": round(self.total_pnl, 2),
            "max_drawdown": round(self.max_drawdown, 2),
            "max_drawdown_pct": round(self.max_drawdown_pct, 2),
            "sharpe_ratio": round(self.sharpe_ratio, 2),
            "signal_accuracy": round(self.signal_accuracy, 4),
            "total_signals": self.total_signals,
        }


class PerformanceTracker:
    """Track per-strategy performance metrics across all trades.

    Usage::

        tracker = PerformanceTracker()
        tracker.record_trade(trade)
        tracker.record_signal("strat_1", profitable=True)
        perf = tracker.get_performance("strat_1")
    """

    def __init__(self) -> None:
        self._performances: dict[str, StrategyPerformance] = {}
        self._trades: dict[str, list[TradeRecord]] = {}
        self._today_start_pnl: dict[str, float] = {}
        self._regime_outcomes: dict[str, deque] = {}

    def record_regime_outcome(self, strategy_id: str, regime, *, win: bool) -> None:
        """Record a trade outcome for a specific regime (rolling 50)."""
        key = f"{strategy_id}:{regime.value}"
        if key not in self._regime_outcomes:
            self._regime_outcomes[key] = deque(maxlen=50)
        self._regime_outcomes[key].append(win)

    def get_regime_win_rate(self, strategy_id: str, regime) -> float | None:
        """Get rolling win rate for strategy in a specific regime. None if no data."""
        key = f"{strategy_id}:{regime.value}"
        outcomes = self._regime_outcomes.get(key)
        if not outcomes:
            return None
        return sum(outcomes) / len(outcomes)

    async def save_regime_outcomes(self, redis) -> int:
        """Persist regime outcome deques to Redis DB 2 for crash recovery.

        Called at EOD (_eod phase) and post_market. Without this, all
        regime-adaptive learning is lost on engine restart.
        Returns number of keys saved.
        """
        import json as _json

        saved = 0
        for key, outcomes in self._regime_outcomes.items():
            if not outcomes:
                continue
            redis_key = f"regime:outcomes:{key}"
            data = _json.dumps(list(outcomes))
            await redis.set(redis_key, data, ex=90 * 86400)  # 90-day TTL
            saved += 1
        return saved

    async def restore_regime_outcomes(self, redis) -> int:
        """Restore regime outcome deques from Redis DB 2 on startup.

        Called at pre_market phase. Prevents loss of adaptive learning
        across engine restarts.
        Returns number of keys restored.
        """
        import json as _json

        restored = 0
        cursor = b"0"
        while True:
            cursor, keys = await redis.scan(cursor, match="regime:outcomes:*", count=100)
            for rkey in keys:
                key_str = rkey.decode() if isinstance(rkey, bytes) else rkey
                raw = await redis.get(key_str)
                if not raw:
                    continue
                try:
                    # key_str = "regime:outcomes:{strategy_id}:{regime}"
                    outcome_key = key_str.replace("regime:outcomes:", "", 1)
                    outcomes = _json.loads(raw)
                    self._regime_outcomes[outcome_key] = deque(outcomes, maxlen=50)
                    restored += 1
                except Exception:
                    pass
            if cursor == b"0" or cursor == 0:
                break
        return restored

    def _get_or_create(self, strategy_id: str) -> StrategyPerformance:
        if strategy_id not in self._performances:
            self._performances[strategy_id] = StrategyPerformance(
                strategy_id=strategy_id,
            )
        return self._performances[strategy_id]

    def record_trade(self, trade: TradeRecord) -> None:
        """Record a completed trade and update performance metrics."""
        perf = self._get_or_create(trade.strategy_id)
        perf.total_trades += 1
        perf.total_pnl += trade.pnl
        perf.total_fees += trade.fees

        if trade.is_winner:
            perf.winning_trades += 1
            perf.gross_profit += trade.pnl
            if trade.pnl > perf.max_win:
                perf.max_win = trade.pnl
        else:
            perf.losing_trades += 1
            perf.gross_loss += abs(trade.pnl)
            if abs(trade.pnl) > perf.max_loss:
                perf.max_loss = abs(trade.pnl)

        # Drawdown tracking
        if perf.total_pnl > perf.peak_pnl:
            perf.peak_pnl = perf.total_pnl
        current_dd = perf.peak_pnl - perf.total_pnl
        if current_dd > perf.max_drawdown:
            perf.max_drawdown = current_dd

        # Store trade for journal/replay
        self._trades.setdefault(trade.strategy_id, []).append(trade)

        logger.info(
            "[%s] Trade recorded: %s %s pnl=%.2f total_pnl=%.2f win_rate=%.1f%%",
            trade.strategy_id,
            trade.symbol,
            "WIN" if trade.is_winner else "LOSS",
            trade.pnl,
            perf.total_pnl,
            perf.win_rate * 100,
        )

    def record_signal(self, strategy_id: str, profitable: bool) -> None:
        """Record a signal outcome for signal accuracy tracking."""
        perf = self._get_or_create(strategy_id)
        perf.total_signals += 1
        if profitable:
            perf.profitable_signals += 1

    def end_of_day(self, strategy_id: str, daily_pnl: float) -> None:
        """Record end-of-day return for Sharpe ratio calculation."""
        perf = self._get_or_create(strategy_id)
        perf.daily_returns.append(daily_pnl)

    def get_performance(self, strategy_id: str) -> StrategyPerformance | None:
        return self._performances.get(strategy_id)

    def get_all_performances(self) -> dict[str, StrategyPerformance]:
        return dict(self._performances)

    def get_trades(self, strategy_id: str) -> list[TradeRecord]:
        return self._trades.get(strategy_id, [])

    def reset_daily(self, strategy_id: str) -> None:
        """Reset daily counters (keep cumulative stats)."""
        perf = self._performances.get(strategy_id)
        if perf:
            self._today_start_pnl[strategy_id] = perf.total_pnl

    def snapshot_all(self) -> list[dict]:
        """Return all strategy performance snapshots."""
        return [p.to_dict() for p in self._performances.values()]

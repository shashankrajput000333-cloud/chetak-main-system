"""Walk-forward optimization -- rolling window parameter search.

Splits historical data into N overlapping train/test windows.
For each window:
  1. Grid-search strategy parameters on training set
  2. Pick best parameters by Sharpe ratio
  3. Validate on out-of-sample test set
  4. Record parameter stability

Final output: per-window results + aggregate OOS metrics.
"""
from __future__ import annotations

import itertools
import logging
from dataclasses import dataclass, field
from datetime import datetime

from .engine import BacktestConfig, BacktestEngine, BacktestResult

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class WalkForwardWindow:
    """Single train/test window with results."""

    train_start: int  # epoch ms
    train_end: int
    test_start: int
    test_end: int
    best_params: dict = field(default_factory=dict)
    train_sharpe: float = 0.0
    train_pnl: float = 0.0
    test_sharpe: float = 0.0
    test_pnl: float = 0.0
    test_trades: int = 0
    test_win_rate: float = 0.0
    test_max_dd: float = 0.0


@dataclass
class WalkForwardResult:
    """Aggregate walk-forward optimization results."""

    strategy_name: str
    symbols: list[str]
    n_windows: int
    windows: list[WalkForwardWindow] = field(default_factory=list)
    # Aggregate OOS metrics
    total_oos_pnl: float = 0.0
    avg_oos_sharpe: float = 0.0
    avg_oos_win_rate: float = 0.0
    parameter_stability: float = 0.0  # 0-1, how stable params are across windows
    best_overall_params: dict = field(default_factory=dict)


class WalkForwardOptimizer:
    """Run walk-forward optimization on strategy parameters.

    Usage::

        optimizer = WalkForwardOptimizer(
            strategy_name="ema_crossover",
            symbols=["NSE:RELIANCE-EQ"],
            param_grid={"fast_period": [5, 9, 12], "slow_period": [15, 21, 30]},
            n_windows=5,
            train_pct=0.7,
        )
        result = await optimizer.run(start_date="2024-01-01", end_date="2025-12-31")
    """

    def __init__(
        self,
        strategy_name: str,
        symbols: list[str],
        param_grid: dict[str, list],
        n_windows: int = 5,
        train_pct: float = 0.7,
        initial_capital: float = 1_000_000.0,
        dsn: str = "",
    ) -> None:
        self._strategy_name = strategy_name
        self._symbols = symbols
        self._param_grid = param_grid
        self._n_windows = n_windows
        self._train_pct = train_pct
        self._capital = initial_capital
        self._dsn = dsn

    def _create_windows(self, start_ts: int, end_ts: int) -> list[WalkForwardWindow]:
        """Create overlapping train/test windows."""
        total = end_ts - start_ts
        window_size = total // self._n_windows
        windows = []
        for i in range(self._n_windows):
            w_start = start_ts + i * window_size
            w_end = w_start + window_size
            train_end = w_start + int(window_size * self._train_pct)
            windows.append(WalkForwardWindow(
                train_start=w_start,
                train_end=train_end,
                test_start=train_end,
                test_end=w_end,
            ))
        return windows

    def _generate_param_combos(self) -> list[dict]:
        """Generate all combinations from parameter grid."""
        keys = list(self._param_grid.keys())
        values = list(self._param_grid.values())
        combos = []
        for combo in itertools.product(*values):
            combos.append(dict(zip(keys, combo)))
        return combos

    async def run(self, start_date: str, end_date: str) -> WalkForwardResult:
        """Execute the full walk-forward optimization."""
        start_ts = int(datetime.fromisoformat(start_date).timestamp() * 1000)
        end_ts = int(datetime.fromisoformat(end_date).timestamp() * 1000)

        windows = self._create_windows(start_ts, end_ts)
        param_combos = self._generate_param_combos()

        logger.info(
            "Walk-forward: %s, %d windows, %d param combinations",
            self._strategy_name,
            len(windows),
            len(param_combos),
        )

        engine = BacktestEngine(dsn=self._dsn)
        all_best_params: list[dict] = []

        for w_idx, window in enumerate(windows):
            logger.info(
                "Window %d/%d: train=%d->%d, test=%d->%d",
                w_idx + 1,
                len(windows),
                window.train_start,
                window.train_end,
                window.test_start,
                window.test_end,
            )

            # ── Grid search on training set ───────────────────────────
            best_sharpe = float("-inf")
            best_params: dict = {}
            best_train_pnl = 0.0

            for params in param_combos:
                config = BacktestConfig(
                    strategy_name=self._strategy_name,
                    strategy_params=params,
                    symbols=self._symbols,
                    start_date=datetime.fromtimestamp(window.train_start / 1000).isoformat(),
                    end_date=datetime.fromtimestamp(window.train_end / 1000).isoformat(),
                    initial_capital=self._capital,
                )
                try:
                    result = await engine.run(config)
                    if result.sharpe_ratio > best_sharpe:
                        best_sharpe = result.sharpe_ratio
                        best_params = params.copy()
                        best_train_pnl = result.total_pnl
                except Exception:
                    logger.exception("Train backtest failed for params %s", params)

            window.best_params = best_params
            window.train_sharpe = round(best_sharpe, 3)
            window.train_pnl = round(best_train_pnl, 2)
            all_best_params.append(best_params)

            # ── Validate on test set ──────────────────────────────────
            if best_params:
                test_config = BacktestConfig(
                    strategy_name=self._strategy_name,
                    strategy_params=best_params,
                    symbols=self._symbols,
                    start_date=datetime.fromtimestamp(window.test_start / 1000).isoformat(),
                    end_date=datetime.fromtimestamp(window.test_end / 1000).isoformat(),
                    initial_capital=self._capital,
                )
                try:
                    test_result = await engine.run(test_config)
                    window.test_sharpe = test_result.sharpe_ratio
                    window.test_pnl = test_result.total_pnl
                    window.test_trades = test_result.total_trades
                    window.test_win_rate = test_result.win_rate
                    window.test_max_dd = test_result.max_drawdown
                except Exception:
                    logger.exception("Test backtest failed for window %d", w_idx + 1)

            logger.info(
                "Window %d result: train_sharpe=%.3f, test_sharpe=%.3f, best_params=%s",
                w_idx + 1,
                window.train_sharpe,
                window.test_sharpe,
                best_params,
            )

        # ── Aggregate results ─────────────────────────────────────────
        oos_pnls = [w.test_pnl for w in windows]
        oos_sharpes = [w.test_sharpe for w in windows]
        oos_win_rates = [w.test_win_rate for w in windows]
        stability = _compute_param_stability(all_best_params)

        # Pick the most frequently selected params as "best overall"
        best_overall = _most_common_params(all_best_params)

        result = WalkForwardResult(
            strategy_name=self._strategy_name,
            symbols=self._symbols,
            n_windows=len(windows),
            windows=windows,
            total_oos_pnl=round(sum(oos_pnls), 2),
            avg_oos_sharpe=round(sum(oos_sharpes) / max(len(oos_sharpes), 1), 3),
            avg_oos_win_rate=round(sum(oos_win_rates) / max(len(oos_win_rates), 1), 2),
            parameter_stability=round(stability, 3),
            best_overall_params=best_overall,
        )

        logger.info(
            "Walk-forward complete: OOS_PnL=%.2f, avg_Sharpe=%.3f, stability=%.3f",
            result.total_oos_pnl,
            result.avg_oos_sharpe,
            result.parameter_stability,
        )
        return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _compute_param_stability(params_list: list[dict]) -> float:
    """Compute parameter stability score (0-1).

    1.0 = all windows selected the same parameters.
    0.0 = every window selected completely different parameters.
    """
    if len(params_list) < 2:
        return 1.0
    matches = 0
    total = 0
    for i in range(len(params_list)):
        for j in range(i + 1, len(params_list)):
            total += 1
            if params_list[i] == params_list[j]:
                matches += 1
    return matches / total if total > 0 else 0.0


def _most_common_params(params_list: list[dict]) -> dict:
    """Return the most frequently occurring parameter set."""
    if not params_list:
        return {}
    # Convert dicts to tuples for hashing
    counts: dict[tuple, int] = {}
    for p in params_list:
        key = tuple(sorted(p.items()))
        counts[key] = counts.get(key, 0) + 1
    best_key = max(counts, key=counts.get)  # type: ignore
    return dict(best_key)

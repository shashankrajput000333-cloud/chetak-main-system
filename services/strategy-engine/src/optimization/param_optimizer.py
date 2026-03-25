"""Strategy parameter optimization -- grid and random search.

Evaluates strategy performance across a parameter space using historical
tick data. Reports results ranked by configurable fitness metric
(Sharpe ratio, profit factor, or total PnL).

Usage::

    optimizer = ParamOptimizer(strategy_cls=EMACrossover, base_config=cfg)
    optimizer.add_param("ema_fast", [5, 9, 12, 15])
    optimizer.add_param("ema_slow", [21, 26, 50])
    results = optimizer.grid_search(historical_ticks)
    best = results[0]
"""
from __future__ import annotations

import itertools
import logging
import math
import random
from dataclasses import dataclass
from typing import Any

from ..models import NormalizedTick
from ..strategies.base import BaseStrategy, Signal

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class OptimizationResult:
    """Result of a single parameter combination evaluation."""

    params: dict[str, Any]
    total_pnl: float = 0.0
    trade_count: int = 0
    win_count: int = 0
    loss_count: int = 0
    max_drawdown: float = 0.0
    sharpe_ratio: float = 0.0
    profit_factor: float = 0.0

    @property
    def win_rate(self) -> float:
        if self.trade_count == 0:
            return 0.0
        return self.win_count / self.trade_count


@dataclass
class ParamSpec:
    """Specification for a single optimizable parameter."""

    name: str
    values: list[Any]
    param_type: str = "discrete"  # "discrete" or "range"
    min_val: float = 0.0
    max_val: float = 0.0
    step: float = 1.0


class ParamOptimizer:
    """Offline strategy parameter optimizer.

    Runs a strategy over historical ticks for each parameter combination
    and ranks results by a fitness metric.
    """

    def __init__(
        self,
        strategy_cls: type[BaseStrategy],
        base_params: dict[str, Any] | None = None,
        fitness_metric: str = "sharpe_ratio",
    ) -> None:
        self._strategy_cls = strategy_cls
        self._base_params = base_params or {}
        self._fitness_metric = fitness_metric
        self._param_specs: list[ParamSpec] = []

    def add_param(
        self,
        name: str,
        values: list[Any] | None = None,
        min_val: float = 0.0,
        max_val: float = 0.0,
        step: float = 1.0,
    ) -> None:
        """Add a parameter to optimize.

        Args:
            name: Parameter name (must match strategy config key).
            values: Explicit list of values to try (grid search).
            min_val: Minimum value for range-based search.
            max_val: Maximum value for range-based search.
            step: Step size for range-based search.
        """
        if values is not None:
            self._param_specs.append(
                ParamSpec(name=name, values=values, param_type="discrete")
            )
        else:
            range_values = []
            v = min_val
            while v <= max_val:
                range_values.append(v)
                v += step
            self._param_specs.append(
                ParamSpec(
                    name=name,
                    values=range_values,
                    param_type="range",
                    min_val=min_val,
                    max_val=max_val,
                    step=step,
                )
            )

    def grid_search(
        self,
        ticks: list[NormalizedTick],
        max_combinations: int = 10_000,
    ) -> list[OptimizationResult]:
        """Exhaustive grid search over all parameter combinations.

        Args:
            ticks: Historical tick data to replay.
            max_combinations: Safety limit to prevent combinatorial explosion.

        Returns:
            Results sorted by fitness metric (best first).
        """
        if not self._param_specs:
            return []

        combos = list(
            itertools.product(*(spec.values for spec in self._param_specs))
        )
        if len(combos) > max_combinations:
            logger.warning(
                "Grid search: %d combinations exceeds limit %d, truncating",
                len(combos),
                max_combinations,
            )
            combos = combos[:max_combinations]

        names = [spec.name for spec in self._param_specs]
        results: list[OptimizationResult] = []

        for combo in combos:
            params = dict(zip(names, combo, strict=False))
            result = self._evaluate(params, ticks)
            results.append(result)

        results.sort(key=lambda r: getattr(r, self._fitness_metric, 0.0), reverse=True)
        return results

    def random_search(
        self,
        ticks: list[NormalizedTick],
        n_trials: int = 100,
    ) -> list[OptimizationResult]:
        """Random search over parameter space.

        Args:
            ticks: Historical tick data to replay.
            n_trials: Number of random combinations to try.

        Returns:
            Results sorted by fitness metric (best first).
        """
        if not self._param_specs:
            return []

        results: list[OptimizationResult] = []
        for _ in range(n_trials):
            params = {
                spec.name: random.choice(spec.values)
                for spec in self._param_specs
            }
            result = self._evaluate(params, ticks)
            results.append(result)

        results.sort(key=lambda r: getattr(r, self._fitness_metric, 0.0), reverse=True)
        return results

    def _evaluate(
        self,
        params: dict[str, Any],
        ticks: list[NormalizedTick],
    ) -> OptimizationResult:
        """Run strategy with given params over ticks, collect performance."""
        merged_params = {**self._base_params, **params}

        # Instantiate fresh strategy
        strategy = self._strategy_cls()

        # Create a minimal config-like object for on_start
        from ..models import StrategyConfig

        config = StrategyConfig(
            strategy_id="optimizer",
            name=f"optimizer_{self._strategy_cls.__name__}",
            strategy_type=self._strategy_cls.__name__,
            symbols=[],
            params=merged_params,
        )
        strategy.on_start(config)

        # Replay ticks and collect signals
        signals: list[tuple[int, Signal]] = []
        for i, tick in enumerate(ticks):
            try:
                signal = strategy.on_tick(tick)
                if signal is not None:
                    signals.append((i, signal))
            except Exception:
                continue

        strategy.on_stop()

        # Compute PnL from signal pairs (entry -> exit)
        result = self._compute_metrics(signals, ticks, params)
        return result

    @staticmethod
    def _compute_metrics(
        signals: list[tuple[int, Signal]],
        ticks: list[NormalizedTick],
        params: dict[str, Any],
    ) -> OptimizationResult:
        """Compute performance metrics from signal sequence."""
        result = OptimizationResult(params=params)

        if not signals:
            return result

        # Pair up BUY/SELL signals for PnL calculation
        position_open = False
        entry_price = 0.0
        total_wins = 0.0
        total_losses = 0.0
        cumulative_pnl = 0.0
        peak_pnl = 0.0
        pnl_series: list[float] = []

        for _, signal in signals:
            sig_val = signal.signal_type.value.upper()
            if sig_val == "BUY" and not position_open:
                entry_price = signal.price
                position_open = True
            elif sig_val == "SELL" and position_open:
                pnl = signal.price - entry_price
                cumulative_pnl += pnl
                pnl_series.append(pnl)
                result.trade_count += 1
                if pnl > 0:
                    result.win_count += 1
                    total_wins += pnl
                elif pnl < 0:
                    result.loss_count += 1
                    total_losses += abs(pnl)
                peak_pnl = max(peak_pnl, cumulative_pnl)
                dd = peak_pnl - cumulative_pnl
                result.max_drawdown = max(result.max_drawdown, dd)
                position_open = False

        result.total_pnl = cumulative_pnl

        # Profit factor
        if total_losses > 0:
            result.profit_factor = total_wins / total_losses

        # Sharpe ratio (annualized assuming daily returns proxy)
        if len(pnl_series) >= 2:
            import numpy as np

            arr = np.array(pnl_series, dtype=np.float64)
            mean = float(np.mean(arr))
            std = float(np.std(arr))
            if std > 0:
                result.sharpe_ratio = (mean / std) * math.sqrt(252)

        return result

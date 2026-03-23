"""Genetic Programming strategy evolver using DEAP.

Evolves trading rules from technical indicator primitives.
Fitness: Sharpe ratio on walk-forward out-of-sample periods.

QCLAW: Q-Logic (numpy + deap only, no infra imports).
DEAP lazily imported -- safe to import without deap installed.

NOTE: pickle is used for DEAP PrimitiveTree serialization because DEAP trees
contain compiled function references that cannot be JSON-serialized. The pickled
data is ONLY generated locally by this module's own evolution process -- never
from untrusted external sources.
"""
from __future__ import annotations

import logging
import math
import pickle  # noqa: S403 — DEAP trees require pickle; data is self-generated
from dataclasses import dataclass
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class GPConfig:
    """Configuration for GP evolution."""

    population_size: int = 500
    n_generations: int = 20
    tournament_size: int = 5
    crossover_prob: float = 0.7
    mutation_prob: float = 0.2
    max_tree_depth: int = 6
    min_fitness_samples: int = 50
    # Walk-forward: train on 70%, test on 30%
    train_ratio: float = 0.7
    # Minimum trades required for a rule to be considered valid
    min_trades: int = 3
    # Risk-free rate for Sharpe (annualized, Indian T-bill ~7%)
    risk_free_rate: float = 0.07


@dataclass(frozen=True, slots=True)
class EvolvedRule:
    """A trading rule evolved by GP."""

    tree_str: str  # String representation of the rule tree
    tree_bytes: bytes  # Pickled DEAP individual for execution
    fitness_sharpe: float  # Walk-forward OOS Sharpe
    n_trades: int  # Number of trades in OOS period
    win_rate: float  # Win rate in OOS period


# ---------------------------------------------------------------------------
# Primitive operations for GP tree (pure Python math, no infra)
# ---------------------------------------------------------------------------


def _gt(a: float, b: float) -> float:
    """Greater than: returns 1.0 if a > b, else 0.0."""
    return 1.0 if a > b else 0.0


def _lt(a: float, b: float) -> float:
    """Less than: returns 1.0 if a < b, else 0.0."""
    return 1.0 if a < b else 0.0


def _add(a: float, b: float) -> float:
    return a + b


def _sub(a: float, b: float) -> float:
    return a - b


def _mul(a: float, b: float) -> float:
    return a * b


def _safe_div(a: float, b: float) -> float:
    """Protected division (returns 0 on divide-by-zero)."""
    return a / b if abs(b) > 1e-10 else 0.0


def _neg(a: float) -> float:
    return -a


def _abs_val(a: float) -> float:
    return abs(a)


def _max_val(a: float, b: float) -> float:
    return max(a, b)


def _min_val(a: float, b: float) -> float:
    return min(a, b)


def _if_then_else(cond: float, a: float, b: float) -> float:
    """If cond > 0, return a, else return b."""
    return a if cond > 0 else b


# All primitives exported for use by the strategy wrapper at inference time.
# These MUST stay in sync with the GP tree compilation context.
GP_PRIMITIVES = {
    "_gt": _gt,
    "_lt": _lt,
    "_add": _add,
    "_sub": _sub,
    "_mul": _mul,
    "_safe_div": _safe_div,
    "_neg": _neg,
    "_abs_val": _abs_val,
    "_max_val": _max_val,
    "_min_val": _min_val,
    "_if_then_else": _if_then_else,
}


def _random_constant() -> float:
    """Ephemeral constant generator for GP trees.

    Module-level function (not lambda) so DEAP individuals can be pickled.
    """
    return round(float(np.random.uniform(-2, 2)), 2)  # noqa: NPY002


# ---------------------------------------------------------------------------
# Backtesting helper (pure math, no infra)
# ---------------------------------------------------------------------------


def _backtest_rule(
    func: Any,
    indicators: np.ndarray,
    closes: np.ndarray,
    n_indicators: int,
) -> dict[str, Any] | None:
    """Backtest a compiled GP rule function on price + indicator data.

    Returns dict with sharpe, n_trades, win_rate or None if insufficient trades.
    """
    returns: list[float] = []
    position = 0  # 0=flat, 1=long
    entry_price = 0.0

    for i in range(len(closes) - 1):
        args = [float(indicators[i, j]) for j in range(n_indicators)]
        try:
            signal = func(*args)
        except Exception:
            continue

        if not math.isfinite(signal):
            continue

        if signal > 0 and position == 0:
            # Enter long
            position = 1
            entry_price = closes[i]
        elif signal <= 0 and position == 1:
            # Exit
            if entry_price > 0:
                ret = (closes[i] - entry_price) / entry_price
                returns.append(ret)
            position = 0

    # Close any open position at end
    if position == 1 and entry_price > 0:
        ret = (closes[-1] - entry_price) / entry_price
        returns.append(ret)

    if len(returns) < 3:
        return None

    avg_ret = float(np.mean(returns))
    std_ret = float(np.std(returns))
    if std_ret < 1e-10:
        return None

    # Annualized Sharpe (252 trading days, rf=7% Indian T-bill)
    per_trade_rf = 0.07 / 252
    sharpe = ((avg_ret - per_trade_rf) / std_ret) * math.sqrt(252)

    wins = sum(1 for r in returns if r > 0)
    return {
        "sharpe": sharpe,
        "n_trades": len(returns),
        "win_rate": wins / len(returns),
    }


# ---------------------------------------------------------------------------
# GP Evolver
# ---------------------------------------------------------------------------


class GPEvolver:
    """Evolve trading rules using genetic programming.

    Terminals: indicator values (RSI, MACD, ATR%, EMA ratios, etc.)
    Operations: gt, lt, add, sub, mul, safe_div, neg, abs, max, min, if_then_else
    Constants: random floats in [-2, 2]
    Fitness: Sharpe ratio on walk-forward OOS

    Usage::

        evolver = GPEvolver()
        rules = evolver.evolve(indicator_data, price_data)
        best_rule = rules[0]  # Sorted by fitness
    """

    def __init__(self, config: GPConfig | None = None) -> None:
        self.config = config or GPConfig()

    def evolve(
        self,
        indicators: np.ndarray,  # (n_bars, n_indicators)
        closes: np.ndarray,  # (n_bars,)
        indicator_names: list[str] | None = None,
    ) -> list[EvolvedRule]:
        """Evolve trading rules from indicator data.

        Args:
            indicators: Matrix of indicator values per bar.
            closes: Close prices aligned with indicators.
            indicator_names: Names for each indicator column.

        Returns:
            List of EvolvedRule sorted by fitness (best first).

        Raises:
            ImportError: If DEAP is not installed.
            ValueError: If input shapes are invalid.
        """
        try:
            from deap import algorithms, base, creator, gp, tools
        except ImportError:
            logger.error("DEAP not installed -- cannot evolve strategies")
            raise

        cfg = self.config
        n_bars, n_indicators = indicators.shape

        if n_bars < cfg.min_fitness_samples:
            logger.warning(
                "Only %d bars, need %d minimum for GP evolution",
                n_bars,
                cfg.min_fitness_samples,
            )
            return []

        if len(closes) != n_bars:
            raise ValueError(
                f"Shape mismatch: indicators has {n_bars} rows, "
                f"closes has {len(closes)} elements"
            )

        if indicator_names is None:
            indicator_names = [f"ind_{i}" for i in range(n_indicators)]

        # Walk-forward split
        split_idx = int(n_bars * cfg.train_ratio)
        train_indicators = indicators[:split_idx]
        train_closes = closes[:split_idx]
        test_indicators = indicators[split_idx:]
        test_closes = closes[split_idx:]

        if len(train_closes) < cfg.min_fitness_samples:
            logger.warning("Training set too small: %d bars", len(train_closes))
            return []

        # ---- DEAP setup ----
        # Clean up any previous creator types to allow re-entrant calls
        # (DEAP uses a global module-level registry)
        for attr in ("FitnessMaxGP", "IndividualGP"):
            if hasattr(creator, attr):
                delattr(creator, attr)

        pset = gp.PrimitiveSet("MAIN", n_indicators)
        pset.addPrimitive(_gt, 2)
        pset.addPrimitive(_lt, 2)
        pset.addPrimitive(_add, 2)
        pset.addPrimitive(_sub, 2)
        pset.addPrimitive(_mul, 2)
        pset.addPrimitive(_safe_div, 2)
        pset.addPrimitive(_neg, 1)
        pset.addPrimitive(_abs_val, 1)
        pset.addPrimitive(_max_val, 2)
        pset.addPrimitive(_min_val, 2)
        pset.addPrimitive(_if_then_else, 3)
        pset.addEphemeralConstant("rand", _random_constant)

        # Rename arguments to indicator names
        renames = {f"ARG{i}": name for i, name in enumerate(indicator_names)}
        pset.renameArguments(**renames)

        # Create fitness and individual types (unique names to avoid clashes)
        creator.create("FitnessMaxGP", base.Fitness, weights=(1.0,))
        creator.create(
            "IndividualGP", gp.PrimitiveTree, fitness=creator.FitnessMaxGP
        )

        toolbox = base.Toolbox()
        toolbox.register(
            "expr", gp.genHalfAndHalf, pset=pset, min_=1, max_=cfg.max_tree_depth
        )
        toolbox.register(
            "individual", tools.initIterate, creator.IndividualGP, toolbox.expr
        )
        toolbox.register("population", tools.initRepeat, list, toolbox.individual)
        toolbox.register("compile", gp.compile, pset=pset)

        def _evaluate(individual: Any) -> tuple[float]:
            """Evaluate an individual on training data."""
            try:
                func = toolbox.compile(expr=individual)
            except Exception:
                return (-100.0,)

            result = _backtest_rule(func, train_indicators, train_closes, n_indicators)
            if result is None:
                return (-100.0,)

            return (result["sharpe"],)

        toolbox.register("evaluate", _evaluate)
        toolbox.register(
            "select", tools.selTournament, tournsize=cfg.tournament_size
        )
        toolbox.register("mate", gp.cxOnePoint)
        toolbox.register("expr_mut", gp.genFull, min_=0, max_=2)
        toolbox.register("mutate", gp.mutUniform, expr=toolbox.expr_mut, pset=pset)

        # Limit tree depth to prevent bloat
        toolbox.decorate(
            "mate",
            gp.staticLimit(
                key=lambda ind: ind.height, max_value=cfg.max_tree_depth
            ),
        )
        toolbox.decorate(
            "mutate",
            gp.staticLimit(
                key=lambda ind: ind.height, max_value=cfg.max_tree_depth
            ),
        )

        # ---- Evolution ----
        pop = toolbox.population(n=cfg.population_size)
        hof = tools.HallOfFame(10)

        logger.info(
            "Starting GP evolution: pop=%d, gen=%d, indicators=%d",
            cfg.population_size,
            cfg.n_generations,
            n_indicators,
        )

        algorithms.eaSimple(
            pop,
            toolbox,
            cxpb=cfg.crossover_prob,
            mutpb=cfg.mutation_prob,
            ngen=cfg.n_generations,
            halloffame=hof,
            verbose=False,
        )

        # ---- Evaluate top individuals on OOS test set ----
        evolved_rules: list[EvolvedRule] = []
        for ind in hof:
            try:
                func = toolbox.compile(expr=ind)
            except Exception:
                continue

            oos_result = _backtest_rule(
                func, test_indicators, test_closes, n_indicators
            )
            if oos_result is None:
                continue

            if oos_result["n_trades"] < cfg.min_trades:
                continue

            evolved_rules.append(
                EvolvedRule(
                    tree_str=str(ind),
                    tree_bytes=pickle.dumps(ind),  # noqa: S301
                    fitness_sharpe=oos_result["sharpe"],
                    n_trades=oos_result["n_trades"],
                    win_rate=oos_result["win_rate"],
                )
            )

        evolved_rules.sort(key=lambda r: r.fitness_sharpe, reverse=True)

        logger.info(
            "GP evolution complete: %d valid rules from hall-of-fame",
            len(evolved_rules),
        )
        return evolved_rules

"""Strategy A/B Testing Framework -- run two versions and compare.

Deploys two versions of the same strategy (e.g. EMA 9/21 vs 12/26):
  * Version A runs live (orders go to OMS)
  * Version B runs in shadow/paper mode (signals tracked, no real orders)
  * After N days, compare performance -> auto-promote winner

Ready for activation when account supports parallel strategy variants.
Needs minimum 8-10 position capacity. Create tests via
POST /api/v1/experiments/ab-test (endpoint to be added).

Usage::

    tester = ABTester(engine)
    tester.create_test(test_config)
    asyncio.create_task(tester.run())
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..engine import StrategyExecutionEngine

logger = logging.getLogger(__name__)


class ABTestStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PROMOTED = "promoted"


@dataclass
class ABTestConfig:
    """Configuration for an A/B test between two strategy variants."""
    test_id: str
    strategy_type: str
    symbols: list[str]
    # Version A (live)
    variant_a_id: str
    variant_a_params: dict
    # Version B (shadow)
    variant_b_id: str
    variant_b_params: dict
    # Test parameters
    duration_days: int = 5
    min_trades: int = 20
    # Which metric to compare
    comparison_metric: str = "sharpe_ratio"  # or "total_pnl", "win_rate"


@dataclass
class ABTestResult:
    """Result of an A/B test."""
    test_id: str
    status: ABTestStatus = ABTestStatus.PENDING
    start_time: float = 0.0
    # Variant A metrics
    a_trades: int = 0
    a_pnl: float = 0.0
    a_win_rate: float = 0.0
    a_sharpe: float = 0.0
    # Variant B metrics
    b_trades: int = 0
    b_pnl: float = 0.0
    b_win_rate: float = 0.0
    b_sharpe: float = 0.0
    # Winner
    winner: str = ""  # "A" or "B"
    promoted_variant: str = ""

    def to_dict(self) -> dict:
        return {
            "test_id": self.test_id,
            "status": self.status.value,
            "a_trades": self.a_trades,
            "a_pnl": round(self.a_pnl, 2),
            "a_win_rate": round(self.a_win_rate, 4),
            "a_sharpe": round(self.a_sharpe, 2),
            "b_trades": self.b_trades,
            "b_pnl": round(self.b_pnl, 2),
            "b_win_rate": round(self.b_win_rate, 4),
            "b_sharpe": round(self.b_sharpe, 2),
            "winner": self.winner,
            "promoted_variant": self.promoted_variant,
        }


class ABTester:
    """Run A/B tests between strategy variants.

    Usage::

        tester = ABTester(engine)
        tester.create_test(config)
        asyncio.create_task(tester.run())
    """

    def __init__(self, engine: StrategyExecutionEngine) -> None:
        self._engine = engine
        self._tests: dict[str, tuple[ABTestConfig, ABTestResult]] = {}
        self._cancel_event = asyncio.Event()

    def create_test(self, config: ABTestConfig) -> str:
        """Create a new A/B test. Returns test_id."""
        result = ABTestResult(test_id=config.test_id)
        self._tests[config.test_id] = (config, result)
        logger.info(
            "A/B test created: %s (%s) -- A=%s vs B=%s for %d days",
            config.test_id,
            config.strategy_type,
            config.variant_a_id,
            config.variant_b_id,
            config.duration_days,
        )
        return config.test_id

    async def start_test(self, test_id: str) -> None:
        """Deploy both variants and start the A/B test."""
        entry = self._tests.get(test_id)
        if entry is None:
            raise ValueError(f"Test not found: {test_id}")

        config, result = entry
        from ..models import StrategyConfig

        # Deploy variant A (live)
        config_a = StrategyConfig(
            strategy_id=config.variant_a_id,
            name=f"AB-Test-A: {config.strategy_type}",
            strategy_type=config.strategy_type,
            symbols=config.symbols,
            params=config.variant_a_params,
        )
        await self._engine.deploy_strategy(config_a)

        # Deploy variant B (shadow -- uses paper_mode at strategy level)
        config_b = StrategyConfig(
            strategy_id=config.variant_b_id,
            name=f"AB-Test-B: {config.strategy_type}",
            strategy_type=config.strategy_type,
            symbols=config.symbols,
            params={**config.variant_b_params, "_shadow_mode": True},
        )
        await self._engine.deploy_strategy(config_b)

        result.status = ABTestStatus.RUNNING
        result.start_time = time.time()
        logger.info("A/B test started: %s", test_id)

    async def run(self) -> None:
        """Background loop to check test durations and evaluate results."""
        logger.info("A/B tester started with %d tests", len(self._tests))

        while not self._cancel_event.is_set():
            for test_id, (config, result) in list(self._tests.items()):
                if result.status != ABTestStatus.RUNNING:
                    continue

                # Check duration
                elapsed_days = (time.time() - result.start_time) / 86400
                if elapsed_days >= config.duration_days:
                    await self._evaluate_test(test_id)

            try:
                await asyncio.wait_for(
                    self._cancel_event.wait(), timeout=3600.0,
                )
                break
            except TimeoutError:
                pass

    async def _evaluate_test(self, test_id: str) -> None:
        """Evaluate A/B test results and determine winner."""
        entry = self._tests.get(test_id)
        if entry is None:
            return

        config, result = entry
        tracker = self._engine.performance_tracker

        # Get variant A performance
        perf_a = tracker.get_performance(config.variant_a_id)
        if perf_a:
            result.a_trades = perf_a.total_trades
            result.a_pnl = perf_a.total_pnl
            result.a_win_rate = perf_a.win_rate
            result.a_sharpe = perf_a.sharpe_ratio

        # Get variant B performance
        perf_b = tracker.get_performance(config.variant_b_id)
        if perf_b:
            result.b_trades = perf_b.total_trades
            result.b_pnl = perf_b.total_pnl
            result.b_win_rate = perf_b.win_rate
            result.b_sharpe = perf_b.sharpe_ratio

        # Determine winner based on comparison metric
        metric = config.comparison_metric
        a_value = getattr(perf_a, metric, 0.0) if perf_a else 0.0
        b_value = getattr(perf_b, metric, 0.0) if perf_b else 0.0

        # Check minimum trade count
        a_enough = result.a_trades >= config.min_trades
        b_enough = result.b_trades >= config.min_trades

        if not a_enough and not b_enough:
            logger.warning(
                "A/B test %s: insufficient trades (A=%d, B=%d, min=%d)",
                test_id, result.a_trades, result.b_trades, config.min_trades,
            )
            result.status = ABTestStatus.COMPLETED
            result.winner = "inconclusive"
        elif b_value > a_value and b_enough:
            result.winner = "B"
            result.status = ABTestStatus.COMPLETED
            logger.info(
                "A/B test %s: WINNER=B (%s: A=%.4f vs B=%.4f)",
                test_id, metric, a_value, b_value,
            )
        else:
            result.winner = "A"
            result.status = ABTestStatus.COMPLETED
            logger.info(
                "A/B test %s: WINNER=A (%s: A=%.4f vs B=%.4f)",
                test_id, metric, a_value, b_value,
            )

        # Undeploy losing variant
        loser_id = config.variant_b_id if result.winner == "A" else config.variant_a_id
        try:
            await self._engine.undeploy_strategy(loser_id)
        except Exception:
            logger.exception("Failed to undeploy loser: %s", loser_id)

    def get_test_result(self, test_id: str) -> ABTestResult | None:
        entry = self._tests.get(test_id)
        return entry[1] if entry else None

    def get_all_results(self) -> list[dict]:
        return [result.to_dict() for _, result in self._tests.values()]

    def cancel(self) -> None:
        self._cancel_event.set()

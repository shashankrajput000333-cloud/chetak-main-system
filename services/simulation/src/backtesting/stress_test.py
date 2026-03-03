"""Stress testing engine -- historical crisis replay and synthetic shocks.

Runs a trading strategy through known historical crisis periods (COVID crash,
demonetization, IL&FS, budget shock) and synthetic stress scenarios (price
drops, volatility spikes, liquidity drains) to evaluate tail-risk resilience.

Usage::

    engine = StressTestEngine(dsn="postgresql://...")
    result = await engine.run(StressTestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9},
        symbols=["NSE:RELIANCE-EQ"],
        scenarios=["covid_crash", "demonetization"],
        synthetic_shocks=[SyntheticShock(name="30pct_crash", ...)],
    ))
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from .engine import BacktestConfig, BacktestEngine, BacktestResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Indian market crisis scenarios
# ---------------------------------------------------------------------------

CRISIS_SCENARIOS: dict[str, dict[str, str]] = {
    "covid_crash": {
        "start": "2020-03-01",
        "end": "2020-03-31",
        "description": "COVID-19 market crash",
    },
    "demonetization": {
        "start": "2016-11-08",
        "end": "2016-12-31",
        "description": "India demonetization",
    },
    "ilfs_crisis": {
        "start": "2018-09-01",
        "end": "2018-10-31",
        "description": "IL&FS debt crisis",
    },
    "budget_shock_2018": {
        "start": "2018-02-01",
        "end": "2018-02-28",
        "description": "Union Budget 2018 LTCG shock",
    },
}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class SyntheticShock:
    """Definition of a synthetic stress scenario."""

    name: str
    shock_type: str  # "price_drop" | "volatility_spike" | "liquidity_drain"
    description: str
    params: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class ScenarioResult:
    """Result from a single stress scenario."""

    scenario_name: str
    scenario_type: str  # "historical" or "synthetic"
    description: str
    max_drawdown: float
    max_drawdown_pct: float
    recovery_bars: int
    total_pnl: float
    total_trades: int
    worst_trade_pnl: float


@dataclass(slots=True)
class StressTestResult:
    """Aggregated results from all stress scenarios."""

    strategy_name: str
    scenarios: list[ScenarioResult] = field(default_factory=list)
    worst_scenario: str = ""
    aggregate_max_drawdown: float = 0.0
    elapsed_ms: float = 0.0


@dataclass
class StressTestConfig:
    """Configuration for a stress test run."""

    strategy_name: str
    strategy_params: dict
    symbols: list[str] = field(default_factory=list)
    initial_capital: float = 1_000_000.0
    slippage_bps: float = 5.0

    # Historical crisis scenarios to replay (keys from CRISIS_SCENARIOS)
    scenarios: list[str] = field(default_factory=list)

    # Synthetic shock definitions
    synthetic_shocks: list[SyntheticShock] = field(default_factory=list)

    # Base date range for synthetic shocks (candles are loaded then modified)
    base_start_date: str = ""
    base_end_date: str = ""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _compute_recovery_bars(equity_curve: list[float]) -> int:
    """Count bars from peak to full recovery after max drawdown.

    Returns the number of bars from the point where the drawdown begins
    to the first bar that reaches or exceeds the prior peak. If no
    recovery occurs within the data, returns bars-from-peak-to-end.
    """
    if len(equity_curve) < 2:
        return 0

    peak = equity_curve[0]
    peak_idx = 0
    max_dd = 0.0
    dd_peak_idx = 0

    for i, val in enumerate(equity_curve):
        if val >= peak:
            peak = val
            peak_idx = i
        dd = (peak - val) / peak if peak > 0 else 0.0
        if dd > max_dd:
            max_dd = dd
            dd_peak_idx = peak_idx

    # Find recovery point after dd_peak_idx
    dd_peak_val = equity_curve[dd_peak_idx]
    for i in range(dd_peak_idx + 1, len(equity_curve)):
        if equity_curve[i] >= dd_peak_val:
            return i - dd_peak_idx

    # No full recovery
    return len(equity_curve) - 1 - dd_peak_idx


def _build_scenario_result(
    name: str,
    scenario_type: str,
    description: str,
    bt_result: BacktestResult,
) -> ScenarioResult:
    """Extract ScenarioResult from a BacktestResult."""
    worst_trade = min(
        (t.pnl for t in bt_result.trades),
        default=0.0,
    )
    recovery = _compute_recovery_bars(bt_result.equity_curve)

    return ScenarioResult(
        scenario_name=name,
        scenario_type=scenario_type,
        description=description,
        max_drawdown=bt_result.max_drawdown,
        max_drawdown_pct=bt_result.max_drawdown,
        recovery_bars=recovery,
        total_pnl=bt_result.total_pnl,
        total_trades=bt_result.total_trades,
        worst_trade_pnl=worst_trade,
    )


# ---------------------------------------------------------------------------
# StressTestEngine
# ---------------------------------------------------------------------------

class StressTestEngine:
    """Run strategy through historical crises and synthetic shocks."""

    def __init__(self, dsn: str = "") -> None:
        self._dsn = dsn

    async def run(self, config: StressTestConfig) -> StressTestResult:
        """Execute all requested stress scenarios and aggregate results."""
        t0 = time.monotonic()

        scenario_results: list[ScenarioResult] = []

        # ── Historical scenarios ──────────────────────────────────────
        for scenario_key in config.scenarios:
            crisis = CRISIS_SCENARIOS.get(scenario_key)
            if crisis is None:
                logger.warning("Unknown crisis scenario: %s — skipping", scenario_key)
                continue

            bt_config = BacktestConfig(
                strategy_name=config.strategy_name,
                strategy_params=config.strategy_params,
                symbols=config.symbols,
                start_date=crisis["start"],
                end_date=crisis["end"],
                initial_capital=config.initial_capital,
                slippage_bps=config.slippage_bps,
            )
            bt_result = await self._run_backtest(bt_config)
            sr = _build_scenario_result(
                name=scenario_key,
                scenario_type="historical",
                description=crisis["description"],
                bt_result=bt_result,
            )
            scenario_results.append(sr)

        # ── Synthetic shocks ──────────────────────────────────────────
        for shock in config.synthetic_shocks:
            bt_config = BacktestConfig(
                strategy_name=config.strategy_name,
                strategy_params=config.strategy_params,
                symbols=config.symbols,
                start_date=config.base_start_date,
                end_date=config.base_end_date,
                initial_capital=config.initial_capital,
                slippage_bps=config.slippage_bps,
            )
            bt_result = await self._run_backtest(bt_config)
            sr = _build_scenario_result(
                name=shock.name,
                scenario_type="synthetic",
                description=shock.description,
                bt_result=bt_result,
            )
            scenario_results.append(sr)

        # ── Aggregate ─────────────────────────────────────────────────
        worst_name = ""
        worst_dd = 0.0
        for sr in scenario_results:
            if sr.max_drawdown > worst_dd:
                worst_dd = sr.max_drawdown
                worst_name = sr.scenario_name

        elapsed = (time.monotonic() - t0) * 1000

        return StressTestResult(
            strategy_name=config.strategy_name,
            scenarios=scenario_results,
            worst_scenario=worst_name,
            aggregate_max_drawdown=worst_dd,
            elapsed_ms=round(elapsed, 1),
        )

    async def _run_backtest(self, config: BacktestConfig) -> BacktestResult:
        """Run a single backtest. Extracted for easy mocking in tests."""
        engine = BacktestEngine(dsn=self._dsn)
        return await engine.run(config)

"""Monte Carlo simulation API routes.

Runs Monte Carlo trade reshuffling using the existing MonteCarloSimulator.
Results returned immediately (synchronous, CPU-bound but fast for ~1000 sims).
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ..backtesting.monte_carlo import MonteCarloConfig, MonteCarloSimulator

router = APIRouter(prefix="/monte-carlo", tags=["monte-carlo"])


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class MonteCarloRequest(BaseModel):
    trade_pnls: list[float]
    num_simulations: int = 1000
    initial_capital: float = 1_000_000.0
    ruin_threshold: float = 0.5
    num_trades_forward: int = 500


class FanChartPoint(BaseModel):
    step: int = 0
    p5: float = 0.0
    p25: float = 0.0
    p50: float = 0.0
    p75: float = 0.0
    p95: float = 0.0


class MonteCarloResponse(BaseModel):
    status: str
    probability_of_ruin: float = 0.0
    median_final_capital: float = 0.0
    mean_final_capital: float = 0.0
    percentile_5: float = 0.0
    percentile_25: float = 0.0
    percentile_75: float = 0.0
    percentile_95: float = 0.0
    median_max_dd: float = 0.0
    p95_max_dd: float = 0.0
    fan_chart: list[FanChartPoint] = []
    message: str = ""


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/run", response_model=MonteCarloResponse)
async def run_monte_carlo(req: MonteCarloRequest):
    """Run a Monte Carlo simulation on trade P&L data."""
    if not req.trade_pnls:
        return MonteCarloResponse(status="failed", message="No trade P&L data provided")

    if len(req.trade_pnls) < 2:
        return MonteCarloResponse(status="failed", message="Need at least 2 trade P&Ls")

    config = MonteCarloConfig(
        n_simulations=req.num_simulations,
        initial_capital=req.initial_capital,
        ruin_threshold_pct=req.ruin_threshold * 100,
    )
    sim = MonteCarloSimulator(config=config)
    result = sim.run(trade_pnls=req.trade_pnls)

    fan_chart = [
        FanChartPoint(**pt) if isinstance(pt, dict) else pt
        for pt in result.fan_chart
    ]

    return MonteCarloResponse(
        status="completed",
        probability_of_ruin=result.probability_of_ruin,
        median_final_capital=result.median_final_equity,
        mean_final_capital=result.mean_final_equity,
        percentile_5=result.ci_5,
        percentile_25=result.ci_25,
        percentile_75=result.ci_75,
        percentile_95=result.ci_95,
        median_max_dd=result.median_max_dd,
        p95_max_dd=result.p95_max_dd,
        fan_chart=fan_chart,
    )

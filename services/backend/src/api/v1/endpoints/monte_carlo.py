"""Monte Carlo simulation endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ...deps import get_monte_carlo_repo
from ....repositories.postgres import PgMonteCarloResultRepository

router = APIRouter()
mc_limiter = rate_limiter.dependency("monte_carlo_run", max_requests=5, window_seconds=60)


# ---------------------------------------------------------------------------
# Models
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
    result_uid: str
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
async def run_monte_carlo(
    req: MonteCarloRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(mc_limiter),
):
    """Run a Monte Carlo simulation on trade P&L data."""
    from uuid import uuid4

    result_uid = str(uuid4())
    if not req.trade_pnls:
        return MonteCarloResponse(result_uid=result_uid, status="failed", message="No trade P&L data provided")

    try:
        # Import Logic layer only
        from ....simulation_bridge import get_monte_carlo_simulator

        sim = get_monte_carlo_simulator()
        result = sim.run(trade_pnls=req.trade_pnls)

        # Map MonteCarloResult field names to API response
        fan_chart_raw = getattr(result, "fan_chart", [])
        fan_chart = [FanChartPoint(**pt) if isinstance(pt, dict) else pt for pt in fan_chart_raw]

        return MonteCarloResponse(
            result_uid=result_uid,
            status="completed",
            probability_of_ruin=getattr(result, "probability_of_ruin", 0.0),
            median_final_capital=getattr(result, "median_final_equity", 0.0),
            mean_final_capital=getattr(result, "mean_final_equity", 0.0),
            percentile_5=getattr(result, "ci_5", 0.0),
            percentile_25=getattr(result, "ci_25", 0.0),
            percentile_75=getattr(result, "ci_75", 0.0),
            percentile_95=getattr(result, "ci_95", 0.0),
            median_max_dd=getattr(result, "median_max_dd", 0.0),
            p95_max_dd=getattr(result, "p95_max_dd", 0.0),
            fan_chart=fan_chart,
        )
    except (ValueError, TypeError, KeyError) as exc:
        return MonteCarloResponse(result_uid=result_uid, status="failed", message=str(exc))
    except RuntimeError as exc:
        return MonteCarloResponse(result_uid=result_uid, status="failed", message=f"Simulation error: {exc}")


@router.get("/{result_uid}", response_model=MonteCarloResponse)
async def get_monte_carlo(
    result_uid: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: PgMonteCarloResultRepository = Depends(get_monte_carlo_repo),
):
    """Retrieve a Monte Carlo result by UID."""
    record = await repo.get_by_uid(result_uid)
    if not record:
        raise HTTPException(status_code=404, detail="Monte Carlo result not found")
    res = record.result if isinstance(record.result, dict) else {}
    fan_raw = res.get("fan_chart", [])
    fan_chart = [FanChartPoint(**pt) if isinstance(pt, dict) else pt for pt in fan_raw]
    return MonteCarloResponse(
        result_uid=record.result_uid,
        status=record.status,
        probability_of_ruin=res.get("probability_of_ruin", 0.0),
        median_final_capital=res.get("median_final_equity", 0.0),
        mean_final_capital=res.get("mean_final_equity", 0.0),
        percentile_5=res.get("ci_5", 0.0),
        percentile_25=res.get("ci_25", 0.0),
        percentile_75=res.get("ci_75", 0.0),
        percentile_95=res.get("ci_95", 0.0),
        median_max_dd=res.get("median_max_dd", 0.0),
        p95_max_dd=res.get("p95_max_dd", 0.0),
        fan_chart=fan_chart,
    )

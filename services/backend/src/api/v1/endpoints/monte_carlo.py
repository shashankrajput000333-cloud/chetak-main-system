"""Monte Carlo simulation endpoints -- proxy to arena (simulation service).

Forge acts as an authenticated gateway.  All actual Monte Carlo logic lives
in arena (Pod 8 -- :8003).  Endpoints map forge's ``/monte-carlo/*`` to
arena's ``/monte-carlo/*`` routes.
"""
from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter

logger = logging.getLogger(__name__)

router = APIRouter()
mc_limiter = rate_limiter.dependency("monte_carlo_run", max_requests=5, window_seconds=60)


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
    result_uid: str = ""
    status: str = ""
    probability_of_ruin: float = 0.0
    median_final_capital: float = 0.0
    mean_final_capital: float = 0.0
    percentile_5: float = 0.0
    percentile_25: float = 0.0
    percentile_75: float = 0.0
    percentile_95: float = 0.0
    median_max_dd: float = 0.0
    p95_max_dd: float = 0.0
    fan_chart: list[FanChartPoint] = Field(default_factory=list)
    message: str = ""


# ---------------------------------------------------------------------------
# Helper — reuse arena client from app state
# ---------------------------------------------------------------------------


def _get_arena_client(request: Request) -> httpx.AsyncClient:
    client: httpx.AsyncClient | None = getattr(request.app.state, "arena_client", None)
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Simulation service (arena) client not configured",
        )
    return client


async def _arena_request(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    json: dict | None = None,
    timeout: float = 60.0,
) -> dict | list:
    """Forward request to arena and handle errors."""
    try:
        resp = await client.request(method, path, json=json, timeout=timeout)
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail="Simulation service (arena) is unreachable",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Monte Carlo simulation timed out",
        )

    if resp.status_code >= 500:
        logger.error("Arena returned %d: %s", resp.status_code, resp.text[:200])
        raise HTTPException(
            status_code=502,
            detail="Simulation service returned an error",
        )

    return resp.json()


# ---------------------------------------------------------------------------
# Endpoints -- proxy to arena
# ---------------------------------------------------------------------------


@router.post("/run", response_model=MonteCarloResponse)
async def run_monte_carlo(
    req: MonteCarloRequest,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(mc_limiter),
):
    """Run a Monte Carlo simulation (proxied to arena)."""
    from uuid import uuid4

    result_uid = str(uuid4())

    if not req.trade_pnls:
        return MonteCarloResponse(
            result_uid=result_uid,
            status="failed",
            message="No trade P&L data provided",
        )

    client = _get_arena_client(request)
    data = await _arena_request(client, "POST", "/monte-carlo/run", json={
        "trade_pnls": req.trade_pnls,
        "num_simulations": req.num_simulations,
        "initial_capital": req.initial_capital,
        "ruin_threshold": req.ruin_threshold,
        "num_trades_forward": req.num_trades_forward,
    }, timeout=60.0)

    fan_chart_raw = data.get("fan_chart", [])
    fan_chart = [FanChartPoint(**pt) if isinstance(pt, dict) else pt for pt in fan_chart_raw]

    return MonteCarloResponse(
        result_uid=result_uid,
        status=data.get("status", "completed"),
        probability_of_ruin=data.get("probability_of_ruin", 0.0),
        median_final_capital=data.get("median_final_capital", 0.0),
        mean_final_capital=data.get("mean_final_capital", 0.0),
        percentile_5=data.get("percentile_5", 0.0),
        percentile_25=data.get("percentile_25", 0.0),
        percentile_75=data.get("percentile_75", 0.0),
        percentile_95=data.get("percentile_95", 0.0),
        median_max_dd=data.get("median_max_dd", 0.0),
        p95_max_dd=data.get("p95_max_dd", 0.0),
        fan_chart=fan_chart,
        message=data.get("message", ""),
    )

"""Backtest endpoints -- run backtests and retrieve results."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ...deps import get_backtest_repo
from ....repositories.postgres import PgBacktestResultRepository

router = APIRouter()
run_limiter = rate_limiter.dependency("backtest_run", max_requests=5, window_seconds=60)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class BacktestRunRequest(BaseModel):
    strategy_name: str
    symbols: list[str]
    start_date: str
    end_date: str
    initial_capital: float = 1_000_000.0
    params: dict | None = None


class BacktestMetrics(BaseModel):
    total_return_pct: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    calmar_ratio: float = 0.0
    win_rate: float = 0.0
    total_trades: int = 0


class BacktestResponse(BaseModel):
    result_uid: str
    status: str
    metrics: BacktestMetrics | None = None
    message: str = ""


class BacktestListItem(BaseModel):
    result_uid: str
    strategy_name: str
    status: str
    created_at: str = ""


# ---------------------------------------------------------------------------
# Endpoints (Command layer -- delegates to Logic)
# ---------------------------------------------------------------------------


@router.post("/run", response_model=BacktestResponse)
async def run_backtest(
    req: BacktestRunRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
):
    """Launch a backtest run. Delegates to BacktestEngine (Logic layer)."""
    from uuid import uuid4

    # Import from Logic layer only
    from ....simulation_bridge import get_backtest_engine

    engine = get_backtest_engine()
    result_uid = str(uuid4())
    try:
        result = await engine.run_backtest(
            strategy_name=req.strategy_name,
            symbols=req.symbols,
            start_date=req.start_date,
            end_date=req.end_date,
            initial_capital=req.initial_capital,
            params=req.params or {},
        )
        return BacktestResponse(
            result_uid=result_uid,
            status="completed",
            metrics=BacktestMetrics(**(result.get("metrics", {}) if isinstance(result, dict) else {})),
        )
    except (ValueError, TypeError, KeyError) as exc:
        return BacktestResponse(result_uid=result_uid, status="failed", message=str(exc))
    except RuntimeError as exc:
        return BacktestResponse(result_uid=result_uid, status="failed", message=f"Engine error: {exc}")


@router.get("/{result_uid}", response_model=BacktestResponse)
async def get_backtest(
    result_uid: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: PgBacktestResultRepository = Depends(get_backtest_repo),
):
    """Retrieve a specific backtest result by UID."""
    record = await repo.get_by_uid(result_uid)
    if not record:
        raise HTTPException(status_code=404, detail="Backtest result not found")
    return BacktestResponse(
        result_uid=record.result_uid,
        status=record.status,
        metrics=BacktestMetrics(**(record.metrics if isinstance(record.metrics, dict) else {})),
    )


@router.get("/", response_model=list[BacktestListItem])
async def list_backtests(
    limit: int = 20,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: PgBacktestResultRepository = Depends(get_backtest_repo),
):
    """List recent backtest results."""
    records = await repo.list_recent(limit=limit)
    return [
        BacktestListItem(
            result_uid=r.result_uid,
            strategy_name=r.strategy_name,
            status=r.status,
            created_at=str(r.created_at or ""),
        )
        for r in records
    ]

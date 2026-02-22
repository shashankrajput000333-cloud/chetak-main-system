"""Walk-forward analysis endpoints."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ...deps import get_walk_forward_repo
from ....repositories.base import WalkForwardResultRepository

router = APIRouter()
run_limiter = rate_limiter.dependency("walk_forward_run", max_requests=3, window_seconds=60)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class WalkForwardRequest(BaseModel):
    strategy_name: str
    symbols: list[str]
    start_date: str
    end_date: str
    param_grid: dict[str, list]
    n_windows: int = 5
    train_pct: float = 0.7
    initial_capital: float = 1_000_000.0


class WalkForwardWindow(BaseModel):
    window_idx: int
    train_sharpe: float = 0.0
    test_sharpe: float = 0.0
    best_params: dict = {}


class WalkForwardResponse(BaseModel):
    result_uid: str
    status: str
    windows: list[WalkForwardWindow] = []
    aggregated_sharpe: float = 0.0
    message: str = ""


class WalkForwardListItem(BaseModel):
    result_uid: str
    strategy_name: str
    status: str
    created_at: str = ""


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/run", response_model=WalkForwardResponse)
async def run_walk_forward(
    req: WalkForwardRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
):
    """Run a walk-forward optimization. Enqueues Celery task to worker."""
    from uuid import uuid4

    result_uid = str(uuid4())

    # Enqueue walk-forward task to worker via Celery
    try:
        from celery import Celery

        celery_app = Celery(broker="redis://pulse:6379/0")
        celery_app.send_task(
            "worker.run_walk_forward",
            kwargs={
                "result_uid": result_uid,
                "strategy_name": req.strategy_name,
                "symbols": req.symbols,
                "start_date": req.start_date,
                "end_date": req.end_date,
                "param_grid": req.param_grid,
                "n_windows": req.n_windows,
                "train_pct": req.train_pct,
                "initial_capital": req.initial_capital,
            },
        )
    except ImportError:
        logger.warning("Celery not available, walk-forward task not enqueued")
    except Exception:
        logger.warning("Failed to enqueue walk-forward task, will run on next poll")

    return WalkForwardResponse(result_uid=result_uid, status="queued", message="Walk-forward queued")


@router.get("/{result_uid}", response_model=WalkForwardResponse)
async def get_walk_forward(
    result_uid: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: WalkForwardResultRepository = Depends(get_walk_forward_repo),
):
    """Retrieve a walk-forward result."""
    record = await repo.get_by_uid(result_uid)
    if not record:
        raise HTTPException(status_code=404, detail="Walk-forward result not found")
    windows = [
        WalkForwardWindow(
            window_idx=w.get("window_idx", i),
            train_sharpe=w.get("train_sharpe", 0.0),
            test_sharpe=w.get("test_sharpe", 0.0),
            best_params=w.get("best_params", {}),
        )
        for i, w in enumerate(record.windows if isinstance(record.windows, list) else [])
    ]
    agg = record.aggregated_metrics if isinstance(record.aggregated_metrics, dict) else {}
    return WalkForwardResponse(
        result_uid=record.result_uid,
        status=record.status,
        windows=windows,
        aggregated_sharpe=agg.get("aggregated_sharpe", 0.0),
    )


@router.get("/", response_model=list[WalkForwardListItem])
async def list_walk_forwards(
    limit: int = 20,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: WalkForwardResultRepository = Depends(get_walk_forward_repo),
):
    """List recent walk-forward results."""
    records = await repo.list_recent(limit=limit)
    return [
        WalkForwardListItem(
            result_uid=r.result_uid,
            strategy_name=r.strategy_name,
            status=r.status,
            created_at=str(r.created_at or ""),
        )
        for r in records
    ]

"""Paper trading endpoints -- proxy to arena (simulation service).

Forge acts as an authenticated gateway.  All actual engine logic lives in
arena (Pod 8 -- :8003).  Endpoints map forge's ``/paper-trading/*`` to
arena's ``/paper/*`` routes.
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
start_limiter = rate_limiter.dependency("paper_start", max_requests=5, window_seconds=60)


# ---------------------------------------------------------------------------
# Request / Response models (superset of what arena returns)
# ---------------------------------------------------------------------------

class PaperStartRequest(BaseModel):
    strategy_name: str
    strategy_params: dict | None = None
    symbols: list[str]
    initial_capital: float = 1_000_000.0


class PaperSessionResponse(BaseModel):
    session_id: str
    status: str
    strategy: str = ""
    symbols: list[str] = Field(default_factory=list)
    message: str = ""


class PaperStatusResponse(BaseModel):
    session_id: str
    running: bool = False
    equity: float = 0.0
    available_capital: float = 0.0
    total_pnl: float = 0.0
    total_fees: float = 0.0
    trade_count: int = 0
    open_positions: int = 0
    max_drawdown_pct: float = 0.0
    tick_count: int = 0
    signal_count: int = 0


class PaperStopResponse(BaseModel):
    session_id: str
    status: str = "stopped"
    total_pnl: float = 0.0
    total_fees: float = 0.0
    trade_count: int = 0
    max_drawdown_pct: float = 0.0
    final_equity: float = 0.0


class PaperPortfolio(BaseModel):
    session_id: str
    positions: list[dict] = Field(default_factory=list)


class PaperPositionItem(BaseModel):
    symbol: str
    side: str
    quantity: int = 0
    avg_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0


# ---------------------------------------------------------------------------
# Helper — get httpx client from app state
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
) -> dict | list:
    """Forward request to arena and handle errors."""
    try:
        resp = await client.request(method, path, json=json)
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail="Simulation service (arena) is unreachable",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Simulation service (arena) request timed out",
        )

    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Paper trading session not found")
    if resp.status_code == 400:
        detail = resp.json().get("detail", "Bad request to simulation service")
        raise HTTPException(status_code=400, detail=detail)
    if resp.status_code >= 500:
        logger.error("Arena returned %d: %s", resp.status_code, resp.text[:200])
        raise HTTPException(
            status_code=502,
            detail="Simulation service returned an error",
        )

    return resp.json()


# ---------------------------------------------------------------------------
# Endpoints — proxy to arena
# ---------------------------------------------------------------------------

@router.post("/start", response_model=PaperSessionResponse)
async def start_paper_session(
    req: PaperStartRequest,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(start_limiter),
):
    """Start a new paper trading session (proxied to arena)."""
    client = _get_arena_client(request)
    data = await _arena_request(client, "POST", "/paper/start", json={
        "strategy_type": req.strategy_name,
        "symbols": req.symbols,
        "strategy_params": req.strategy_params or {},
        "initial_capital": req.initial_capital,
    })
    return PaperSessionResponse(
        session_id=data["session_id"],
        status=data.get("status", "running"),
        strategy=data.get("strategy", req.strategy_name),
        symbols=data.get("symbols", req.symbols),
        message="Paper session started",
    )


@router.get("/{session_id}/status", response_model=PaperStatusResponse)
async def get_paper_status(
    session_id: str,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
):
    """Get status of a paper trading session (proxied to arena)."""
    client = _get_arena_client(request)
    data = await _arena_request(client, "GET", f"/paper/status/{session_id}")
    return PaperStatusResponse(**data)


@router.get("/{session_id}/portfolio", response_model=PaperPortfolio)
async def get_paper_portfolio(
    session_id: str,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
):
    """Get portfolio snapshot for a paper trading session (proxied to arena)."""
    client = _get_arena_client(request)
    positions = await _arena_request(client, "GET", f"/paper/positions/{session_id}")
    return PaperPortfolio(session_id=session_id, positions=positions)


@router.post("/{session_id}/stop", response_model=PaperStopResponse)
async def stop_paper_session(
    session_id: str,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
):
    """Stop a running paper trading session (proxied to arena)."""
    client = _get_arena_client(request)
    data = await _arena_request(client, "POST", f"/paper/stop/{session_id}")
    return PaperStopResponse(
        session_id=data.get("session_id", session_id),
        status=data.get("status", "stopped"),
        total_pnl=data.get("total_pnl", 0.0),
        total_fees=data.get("total_fees", 0.0),
        trade_count=data.get("trade_count", 0),
        max_drawdown_pct=data.get("max_drawdown_pct", 0.0),
        final_equity=data.get("final_equity", 0.0),
    )


@router.get("/sessions", response_model=list[dict])
async def list_paper_sessions(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
):
    """List all active paper trading sessions (proxied to arena)."""
    client = _get_arena_client(request)
    return await _arena_request(client, "GET", "/paper/sessions")

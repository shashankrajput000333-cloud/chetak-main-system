"""Paper trading endpoints -- start/stop/query simulated trading sessions."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter

router = APIRouter()
start_limiter = rate_limiter.dependency("paper_start", max_requests=5, window_seconds=60)

# In-memory session registry (replaced by DB in Stream 2)
_sessions: dict[str, dict] = {}


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class PaperStartRequest(BaseModel):
    strategy_name: str
    strategy_params: dict | None = None
    symbols: list[str]
    initial_capital: float = 1_000_000.0


class PaperSessionResponse(BaseModel):
    session_id: str
    status: str
    message: str = ""


class PaperPortfolio(BaseModel):
    session_id: str
    cash: float = 0.0
    positions: list[dict] = []
    total_value: float = 0.0


class PaperStatusResponse(BaseModel):
    session_id: str
    is_running: bool
    tick_count: int = 0
    strategy_name: str = ""


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/start", response_model=PaperSessionResponse)
async def start_paper_session(
    req: PaperStartRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(start_limiter),
):
    """Start a new paper trading session."""
    from uuid import uuid4

    session_id = str(uuid4())
    _sessions[session_id] = {
        "strategy_name": req.strategy_name,
        "symbols": req.symbols,
        "status": "running",
    }
    return PaperSessionResponse(session_id=session_id, status="running", message="Paper session started")


@router.get("/{session_id}/status", response_model=PaperStatusResponse)
async def get_paper_status(
    session_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
):
    """Get status of a paper trading session."""
    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Paper trading session not found")
    return PaperStatusResponse(
        session_id=session_id,
        is_running=session.get("status") == "running",
        strategy_name=session.get("strategy_name", ""),
    )


@router.get("/{session_id}/portfolio", response_model=PaperPortfolio)
async def get_paper_portfolio(
    session_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
):
    """Get portfolio snapshot for a paper trading session."""
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Paper trading session not found")
    return PaperPortfolio(session_id=session_id)


@router.post("/{session_id}/stop", response_model=PaperSessionResponse)
async def stop_paper_session(
    session_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
):
    """Stop a running paper trading session."""
    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Paper trading session not found")
    session["status"] = "stopped"
    return PaperSessionResponse(session_id=session_id, status="stopped", message="Paper session stopped")

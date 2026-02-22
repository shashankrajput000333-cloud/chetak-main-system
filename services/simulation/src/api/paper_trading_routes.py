"""Paper trading API routes -- wired to real session registry."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..paper_trading.session_registry import session_registry

router = APIRouter(prefix="/paper", tags=["paper-trading"])


class PaperSessionRequest(BaseModel):
    strategy_type: str
    symbols: list[str]
    initial_capital: float = 1_000_000.0
    strategy_params: dict = Field(default_factory=dict)


@router.post("/start")
async def start_session(req: PaperSessionRequest) -> dict:
    """Create and start a new paper trading session."""
    try:
        engine = await session_registry.create_session(
            strategy_name=req.strategy_type,
            symbols=req.symbols,
            strategy_params=req.strategy_params,
            initial_capital=req.initial_capital,
        )
        return {
            "session_id": engine.session_id,
            "status": "running",
            "strategy": req.strategy_type,
            "symbols": req.symbols,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/stop/{session_id}")
async def stop_session(session_id: str) -> dict:
    """Stop a paper trading session and return results."""
    result = await session_registry.stop_session(session_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "session_id": result.session_id,
        "status": "stopped",
        "total_pnl": result.total_pnl,
        "total_fees": result.total_fees,
        "trade_count": result.trade_count,
        "max_drawdown_pct": result.max_drawdown_pct,
        "final_equity": result.final_equity,
    }


@router.get("/status/{session_id}")
async def session_status(session_id: str) -> dict:
    """Get current status of a paper trading session."""
    engine = session_registry.get_session(session_id)
    if engine is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return engine.get_status()


@router.get("/positions/{session_id}")
async def session_positions(session_id: str) -> list[dict]:
    """Get open positions for a paper trading session."""
    engine = session_registry.get_session(session_id)
    if engine is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return [
        {
            "symbol": pos.symbol,
            "side": pos.side,
            "quantity": pos.quantity,
            "avg_price": pos.avg_price,
            "unrealized_pnl": round(pos.unrealized_pnl, 2),
            "realized_pnl": round(pos.realized_pnl, 2),
        }
        for pos in engine.portfolio.positions.values()
    ]


@router.get("/sessions")
async def list_sessions() -> list[dict]:
    """List all active paper trading sessions."""
    return session_registry.list_sessions()

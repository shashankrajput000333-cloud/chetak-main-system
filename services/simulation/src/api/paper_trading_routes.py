"""Paper trading API routes."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/paper", tags=["paper-trading"])


class PaperSessionRequest(BaseModel):
    strategy_type: str
    symbols: list[str]
    initial_capital: float = 100_000.0


@router.post("/start")
async def start_session(req: PaperSessionRequest):
    return {"session_id": "pending", "status": "starting"}


@router.post("/stop/{session_id}")
async def stop_session(session_id: str):
    return {"session_id": session_id, "status": "stopped"}


@router.get("/status/{session_id}")
async def session_status(session_id: str):
    return {"session_id": session_id, "status": "not_found"}


@router.get("/positions/{session_id}")
async def session_positions(session_id: str):
    return []

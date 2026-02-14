"""Scanner API routes."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/scanner", tags=["scanner"])


class ScanRequest(BaseModel):
    filters: list[dict] = []
    universe: str = "nifty500"


@router.post("/run")
async def run_scan(req: ScanRequest):
    return {"status": "completed", "results": []}


@router.get("/universes")
async def list_universes():
    return [{"name": "nifty50", "size": 50}, {"name": "nifty500", "size": 500}]

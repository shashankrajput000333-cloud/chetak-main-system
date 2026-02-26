"""Scanner endpoints -- proxy to arena (simulation service).

Forge acts as an authenticated gateway.  Scanner logic lives
in arena (Pod 8 -- :8003).
"""
from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ....core.auth import require_roles

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class ScanRequest(BaseModel):
    filters: list[dict] = []
    universe: str = "nifty500"


class ScanResponse(BaseModel):
    status: str = ""
    results: list[dict] = []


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


# ---------------------------------------------------------------------------
# Endpoints -- proxy to arena
# ---------------------------------------------------------------------------


@router.post("/run", response_model=ScanResponse)
async def run_scan(
    req: ScanRequest,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
):
    """Run a stock scan (proxied to arena)."""
    client = _get_arena_client(request)
    try:
        resp = await client.request(
            "POST", "/scanner/run",
            json={"filters": req.filters, "universe": req.universe},
            timeout=30.0,
        )
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="Simulation service (arena) is unreachable")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Scanner timed out")

    if resp.status_code >= 500:
        logger.error("Arena returned %d: %s", resp.status_code, resp.text[:200])
        raise HTTPException(status_code=502, detail="Simulation service returned an error")

    data = resp.json()
    return ScanResponse(
        status=data.get("status", ""),
        results=data.get("results", []),
    )

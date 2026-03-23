"""Scanner endpoints -- proxy to arena (simulation service).

Forge acts as an authenticated gateway.  Scanner logic lives
in arena (Pod 8 -- :8003).
"""
from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ....core.auth import require_roles
from ...deps import get_arena_client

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
# Endpoints -- proxy to arena
# ---------------------------------------------------------------------------


@router.post("/run", response_model=ScanResponse)
async def run_scan(
    req: ScanRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Run a stock scan (proxied to arena)."""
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

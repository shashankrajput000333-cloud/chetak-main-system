"""Instrument search endpoint — symbol autocomplete for frontend.

Refactored to use InstrumentService (service-layer DI).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....services.base import InstrumentService
from ...deps import get_instrument_service

router = APIRouter()
search_limiter = rate_limiter.dependency("instrument_search", max_requests=60, window_seconds=60)


class InstrumentSearchResult(BaseModel):
    symbol: str
    exchange: str = "NSE"
    segment: str = "EQ"
    name: str = ""
    lot_size: int = 1
    tick_size: float = 0.05


@router.get("/search", response_model=list[InstrumentSearchResult])
async def search_instruments(
    q: str = "",
    exchange: str | None = None,
    segment: str | None = None,
    limit: int = 20,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(search_limiter),
    svc: InstrumentService = Depends(get_instrument_service),
):
    """Search instruments by symbol prefix (ILIKE match)."""
    if not q:
        return []
    results = await svc.search(q, exchange=exchange or "NSE", segment=segment, limit=limit)
    return [InstrumentSearchResult(**r) for r in results]

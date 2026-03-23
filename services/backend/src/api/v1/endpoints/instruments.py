"""Instrument search and metadata endpoints.

Refactored to use InstrumentService (service-layer DI).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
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


class InstrumentMetadataResponse(BaseModel):
    """Full instrument metadata including fundamental data."""

    symbol: str
    exchange: str = "NSE"
    segment: str = "EQ"
    lot_size: int = 1
    tick_size: float = 0.05
    circuit_limit_pct: float = 20.0
    sector: str = ""
    isin: str = ""
    is_active: bool = True
    market_cap: float | None = None
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    expiry_date: str | None = None
    strike_price: float | None = None
    option_type: str | None = None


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


@router.get("/{symbol}/metadata", response_model=InstrumentMetadataResponse)
async def get_instrument_metadata(
    symbol: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    svc: InstrumentService = Depends(get_instrument_service),
):
    """Get full metadata for a specific instrument.

    Returns lot_size, sector, market_cap, circuit_limit_pct, tick_size,
    exchange, segment, and fundamental data when available.
    """
    data = await svc.get_metadata(symbol)
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Instrument not found: {symbol}",
        )
    return InstrumentMetadataResponse(**data)

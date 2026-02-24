"""Instrument search endpoint -- symbol autocomplete for frontend."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter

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
    request: Request,
    q: str = "",
    exchange: str | None = None,
    segment: str | None = None,
    limit: int = 20,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(search_limiter),
):
    """Search instruments by symbol prefix (ILIKE match)."""
    if not q or len(q) < 1:
        return []

    from .. import deps as _deps
    pool = _deps._pool(request)

    query = """
        SELECT symbol, exchange, segment, lot_size, tick_size
        FROM instruments
        WHERE symbol ILIKE $1
    """
    params: list = [f"{q}%"]
    idx = 2

    if exchange:
        query += f" AND exchange = ${idx}"
        params.append(exchange)
        idx += 1
    if segment:
        query += f" AND segment = ${idx}"
        params.append(segment)
        idx += 1

    query += f" AND is_active = true ORDER BY symbol LIMIT ${idx}"
    params.append(min(limit, 50))

    try:
        rows = await pool.fetch(query, *params)
    except Exception:
        return []

    return [
        InstrumentSearchResult(
            symbol=r["symbol"],
            exchange=r["exchange"],
            segment=r.get("segment", "EQ"),
            lot_size=r.get("lot_size", 1),
            tick_size=float(r.get("tick_size", 0.05)),
        )
        for r in rows
    ]

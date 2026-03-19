"""Concrete InstrumentService — instrument search and lookup."""
from __future__ import annotations

import logging
from typing import Any

from ..base import InstrumentService

logger = logging.getLogger(__name__)


class InstrumentServiceImpl(InstrumentService):
    """Instrument search using ILIKE on DB pool.

    Currently uses raw pool (instruments.py pattern) — will be migrated
    to InstrumentRepository once repo supports search.
    """

    def __init__(self, db_pool: Any) -> None:
        self._pool = db_pool

    async def search(
        self, q: str, exchange: str = "NSE",
        segment: str | None = None, limit: int = 50,
    ) -> list[dict[str, Any]]:
        query = q.strip()
        if not query:
            return []

        clauses = ["(symbol ILIKE $1 OR name ILIKE $1)"]
        args: list[Any] = [f"%{query}%"]
        idx = 2

        if exchange:
            clauses.append(f"exchange = ${idx}")
            args.append(exchange)
            idx += 1

        if segment:
            clauses.append(f"segment = ${idx}")
            args.append(segment)
            idx += 1

        args.append(min(limit, 200))
        where = " AND ".join(clauses)
        rows = await self._pool.fetch(
            f"SELECT * FROM instruments WHERE {where} ORDER BY symbol LIMIT ${idx}",  # noqa: S608
            *args,
        )
        return [
            {
                "symbol": r["symbol"],
                "exchange": r.get("exchange", "NSE"),
                "segment": r.get("segment", "EQ"),
                "lot_size": int(r.get("lot_size", 1)),
                "tick_size": float(r.get("tick_size", 0.05)),
                "sector": r.get("sector", ""),
                "isin": r.get("isin", ""),
                "is_active": bool(r.get("is_active", True)),
            }
            for r in rows
        ]

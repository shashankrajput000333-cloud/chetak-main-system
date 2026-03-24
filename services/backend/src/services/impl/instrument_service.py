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

        # instruments table has no 'name' column — search symbol only
        clauses = ["symbol ILIKE $1"]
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

    async def get_metadata(self, symbol: str) -> dict[str, Any] | None:
        """Fetch full metadata for a single instrument by exact symbol match.

        Queries the ``instruments`` table joined with ``fundamental_data``
        for market_cap.  Returns None if the symbol does not exist.
        """
        row = await self._pool.fetchrow(
            """
            SELECT
                i.symbol,
                i.exchange,
                i.segment,
                i.lot_size,
                i.tick_size,
                i.circuit_limit_pct,
                i.sector,
                i.isin,
                i.is_active,
                i.expiry_date,
                i.strike_price,
                i.option_type,
                f.market_cap,
                f.pe_ratio,
                f.pb_ratio,
                f.sector AS fundamental_sector
            FROM instruments i
            LEFT JOIN fundamental_data f ON f.symbol = i.symbol
            WHERE i.symbol = $1
            LIMIT 1
            """,
            symbol,
        )
        if row is None:
            return None

        return {
            "symbol": row["symbol"],
            "exchange": row.get("exchange", "NSE"),
            "segment": row.get("segment", "EQ"),
            "lot_size": int(row.get("lot_size", 1)),
            "tick_size": float(row.get("tick_size", 0.05)),
            "circuit_limit_pct": float(row["circuit_limit_pct"]) if row.get("circuit_limit_pct") is not None else 20.0,
            "sector": row.get("sector") or row.get("fundamental_sector") or "",
            "isin": row.get("isin", ""),
            "is_active": bool(row.get("is_active", True)),
            "market_cap": float(row["market_cap"]) if row.get("market_cap") is not None else None,
            "pe_ratio": float(row["pe_ratio"]) if row.get("pe_ratio") is not None else None,
            "pb_ratio": float(row["pb_ratio"]) if row.get("pb_ratio") is not None else None,
            "expiry_date": str(row["expiry_date"]) if row.get("expiry_date") is not None else None,
            "strike_price": float(row["strike_price"]) if row.get("strike_price") is not None else None,
            "option_type": row.get("option_type"),
        }

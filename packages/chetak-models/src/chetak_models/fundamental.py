"""Fundamental data model for enriching strategy signals with company financials.

Data sources: NSE India (free), FactSet/Morningstar (future paid integration).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class FundamentalData:
    """Company fundamental data for a single symbol."""

    symbol: str
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    market_cap: float | None = None
    sector: str = ""
    industry: str = ""
    earnings_date: date | None = None
    dividend_yield: float | None = None
    eps: float | None = None
    book_value: float | None = None
    face_value: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    updated_at: str = ""

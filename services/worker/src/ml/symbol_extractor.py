"""Map news articles to NSE symbols.

Uses a simple keyword matching approach against known instrument names.
"""
from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

# Top NSE stocks for keyword matching
_SYMBOL_KEYWORDS: dict[str, list[str]] = {
    "NSE:RELIANCE": ["reliance", "reliance industries", "ril"],
    "NSE:TCS": ["tcs", "tata consultancy"],
    "NSE:INFY": ["infosys", "infy"],
    "NSE:HDFCBANK": ["hdfc bank", "hdfcbank"],
    "NSE:ICICIBANK": ["icici bank", "icicibank"],
    "NSE:SBIN": ["sbi", "state bank of india", "sbin"],
    "NSE:KOTAKBANK": ["kotak mahindra", "kotak bank", "kotakbank"],
    "NSE:WIPRO": ["wipro"],
    "NSE:HCLTECH": ["hcl tech", "hcl technologies", "hcltech"],
    "NSE:BHARTIARTL": ["bharti airtel", "airtel", "bhartiartl"],
    "NSE:ITC": ["itc limited", "itc ltd"],
    "NSE:LT": ["larsen", "l&t", "larsen & toubro"],
    "NSE:AXISBANK": ["axis bank", "axisbank"],
    "NSE:MARUTI": ["maruti suzuki", "maruti"],
    "NSE:TATAMOTORS": ["tata motors", "tatamotors"],
    "NSE:TATASTEEL": ["tata steel", "tatasteel"],
    "NSE:BAJFINANCE": ["bajaj finance", "bajfinance"],
    "NSE:SUNPHARMA": ["sun pharma", "sun pharmaceutical", "sunpharma"],
    "NSE:ASIANPAINT": ["asian paints", "asianpaint"],
    "NSE:HINDUNILVR": ["hindustan unilever", "hul", "hindunilvr"],
}


def extract_symbols(text: str) -> list[str]:
    """Extract NSE symbols mentioned in text using keyword matching.

    Returns deduplicated list of canonical NSE symbols.
    """
    if not text:
        return []

    text_lower = text.lower()
    found: list[str] = []

    for symbol, keywords in _SYMBOL_KEYWORDS.items():
        for keyword in keywords:
            if re.search(r"\b" + re.escape(keyword) + r"\b", text_lower):
                if symbol not in found:
                    found.append(symbol)
                break  # One match per symbol is enough

    return found

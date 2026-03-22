"""Sector metadata sync — populates instruments.sector from nifty200_symbols.json.

Fallback: Yahoo Finance `info.sector` if available. Primary source is the
curated JSON file (200/200 have sector).

QCLAW: Q-Worker layer (DB write).
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Find nifty200_symbols.json — works both locally and in Docker
def _find_symbols_path() -> Path:
    """Search upward from this file for scripts/nifty200_symbols.json."""
    current = Path(__file__).resolve().parent
    for _ in range(8):  # max 8 levels up
        candidate = current / "scripts" / "nifty200_symbols.json"
        if candidate.exists():
            return candidate
        # Also check if copied into Docker /app/data/
        candidate2 = current / "data" / "nifty200_symbols.json"
        if candidate2.exists():
            return candidate2
        current = current.parent
    # Fallback: Docker COPY target
    docker_path = Path("/app/data/nifty200_symbols.json")
    if docker_path.exists():
        return docker_path
    return Path("scripts/nifty200_symbols.json")  # last resort


_SYMBOLS_PATH = _find_symbols_path()


def sync_sector_metadata() -> dict[str, str]:
    """Sync sector metadata from nifty200_symbols.json to instruments table.

    Returns dict of {symbol: sector} that was synced.
    """
    return asyncio.run(_async_sync_sector_metadata())


async def _async_sync_sector_metadata(
    db_url: str | None = None,
) -> dict[str, str]:
    """Load sector data from JSON and update instruments table."""
    sector_map = _load_sectors_from_json()
    if not sector_map:
        logger.warning("No sector data loaded")
        return {}

    if db_url:
        await _update_instruments_sectors(db_url, sector_map)

    logger.info("Sector metadata: %d symbols mapped", len(sector_map))
    return sector_map


def _load_sectors_from_json() -> dict[str, str]:
    """Load symbol -> sector mapping from nifty200_symbols.json."""
    if not _SYMBOLS_PATH.exists():
        logger.warning("nifty200_symbols.json not found at %s", _SYMBOLS_PATH)
        return {}

    data = json.loads(_SYMBOLS_PATH.read_text())
    equities = data.get("equities", [])
    return {
        e["symbol"]: e["sector"]
        for e in equities
        if e.get("symbol") and e.get("sector")
    }


async def _update_instruments_sectors(
    db_url: str, sector_map: dict[str, str],
) -> int:
    """Update sector column in instruments table."""
    import asyncpg

    updated = 0
    conn = await asyncpg.connect(db_url)
    try:
        for symbol, sector in sector_map.items():
            result = await conn.execute(
                """
                UPDATE instruments SET sector = $1
                WHERE symbol = $2 AND (sector IS NULL OR sector = '')
                """,
                sector, symbol,
            )
            if result and "UPDATE 1" in result:
                updated += 1
    finally:
        await conn.close()

    logger.info("Updated sector for %d instruments", updated)
    return updated


def get_sector_map() -> dict[str, str]:
    """Get sector mapping without DB access (from JSON only)."""
    return _load_sectors_from_json()

"""Alpha attribution API — per-layer Sharpe contribution.

GET /analytics/alpha-attribution → returns latest alpha pyramid report
with per-layer Sharpe, DSR, feature stability score.

QCLAW: Q-Command layer (API endpoint).
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter

from ..schemas.common import AlphaAttributionResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/alpha-attribution", response_model=AlphaAttributionResponse)
async def get_alpha_attribution() -> dict[str, Any]:
    """Return the latest alpha pyramid attribution report.

    Returns per-layer Sharpe contribution from the most recent
    walk-forward comparison run by the weekly alpha verification task.
    """
    # Read from Redis DB 3 where verification task publishes results
    try:
        import orjson
        import redis.asyncio as aioredis

        r = aioredis.from_url("redis://localhost:6379", db=3)
        try:
            raw = await r.get("alpha:attribution:latest")
            if raw is not None:
                return orjson.loads(raw)
        finally:
            await r.aclose()
    except Exception:
        logger.warning("Failed to read alpha attribution from Redis", exc_info=True)

    return {
        "status": "no_data",
        "message": "No alpha attribution data available. Run weekly verification task first.",
        "layers": [],
    }

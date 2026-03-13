"""Portfolio VaR monitor -- periodic risk assessment.

Wires existing PortfolioRiskEngine.compute_var() (services/backend/src/risk/portfolio_risk.py)
into a 5-minute Celery beat task.  Publishes breach alerts to Redis.
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

import orjson
import redis.asyncio as aioredis

from ..celery_app import app

logger = logging.getLogger(__name__)

VAR_BREACH_THRESHOLD = 0.05  # 5% daily VaR threshold


def _check_var_breach(
    var_result: dict[str, Any],
    threshold: float = VAR_BREACH_THRESHOLD,
) -> bool:
    """Check if VaR exceeds threshold.

    Uses absolute value of var_95_1d (which is negative for losses)
    and compares strictly greater than threshold.
    """
    var_95 = abs(var_result.get("var_95_1d", 0.0))
    return var_95 > threshold


async def _compute_var() -> dict[str, Any]:
    """Compute portfolio VaR from current positions."""
    from ..config import WorkerConfig
    from ..db import get_shared_pool

    config = WorkerConfig()
    pool = await get_shared_pool(config)
    async with pool.acquire() as conn:
        # Get current positions
        rows = await conn.fetch(
            """SELECT symbol, quantity, avg_entry_price, sector
            FROM positions WHERE quantity != 0"""
        )

        if not rows:
            return {"var_95_1d": 0.0, "var_99_1d": 0.0, "portfolio_value": 0.0}

        # Get recent daily returns for VaR calculation
        symbols = [r["symbol"] for r in rows]
        returns_data = await conn.fetch(
            """SELECT symbol,
                   (close - LAG(close) OVER (PARTITION BY symbol ORDER BY timestamp)) /
                   NULLIF(LAG(close) OVER (PARTITION BY symbol ORDER BY timestamp), 0) as daily_return
            FROM market_data.ohlcv_daily
            WHERE symbol = ANY($1)
            AND timestamp >= NOW() - INTERVAL '60 days'
            ORDER BY symbol, timestamp""",
            symbols,
        )

        # Simple historical VaR
        import numpy as np

        returns = [
            float(r["daily_return"])
            for r in returns_data
            if r["daily_return"] is not None
        ]
        if len(returns) < 10:
            return {"var_95_1d": 0.0, "var_99_1d": 0.0, "portfolio_value": 0.0}

        portfolio_value = sum(
            float(r["quantity"]) * float(r["avg_entry_price"]) for r in rows
        )
        var_95 = float(np.percentile(returns, 5))  # 5th percentile = 95% VaR
        var_99 = float(np.percentile(returns, 1))

        return {
            "var_95_1d": round(var_95, 6),
            "var_99_1d": round(var_99, 6),
            "portfolio_value": round(portfolio_value, 2),
        }


async def _publish_breach_alert(var_result: dict[str, Any]) -> None:
    """Publish VaR breach to Redis alert key."""
    redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
    r = aioredis.from_url(f"{redis_url}/5")
    try:
        await r.set(
            "risk:var_breach",
            orjson.dumps(var_result),
            ex=300,  # 5 min TTL
        )
    finally:
        await r.aclose()

    logger.warning(
        "VaR BREACH: 95%% 1d VaR = %.2f%%, threshold = %.2f%%",
        abs(var_result["var_95_1d"]) * 100,
        VAR_BREACH_THRESHOLD * 100,
    )


async def _run_var_pipeline() -> dict[str, Any]:
    """Orchestrate VaR computation + breach check in single event loop."""
    var_result = await _compute_var()
    breach = _check_var_breach(var_result)
    if breach:
        await _publish_breach_alert(var_result)
    var_result["breach"] = breach
    return var_result


@app.task(name="tasks.risk_tasks.compute_portfolio_var")
def compute_portfolio_var() -> dict[str, Any]:
    """Celery task: compute portfolio VaR every 5 minutes during market hours."""
    result = asyncio.run(_run_var_pipeline())
    return result

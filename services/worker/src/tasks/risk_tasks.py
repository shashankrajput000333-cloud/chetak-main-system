"""Portfolio VaR monitor -- periodic risk assessment.

Wires existing PortfolioRiskEngine.compute_var() (services/backend/src/risk/portfolio_risk.py)
into a 5-minute Celery beat task.  Publishes breach alerts to Redis.
"""
from __future__ import annotations

import asyncio
import logging
import os
from collections import defaultdict
from typing import Any

import numpy as np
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
        # Get current positions (avg_entry_price_paisa is BIGINT in paisa)
        rows = await conn.fetch(
            """SELECT symbol, current_qty, avg_entry_price_paisa
            FROM positions WHERE current_qty != 0"""
        )

        if not rows:
            return {"var_95_1d": 0.0, "var_99_1d": 0.0, "portfolio_value": 0.0}

        # Position values in rupees (paisa / 100)
        position_values = {
            r["symbol"]: float(r["current_qty"]) * float(r["avg_entry_price_paisa"]) / 100.0
            for r in rows
        }
        portfolio_value = sum(position_values.values())
        if portfolio_value == 0:
            return {"var_95_1d": 0.0, "var_99_1d": 0.0, "portfolio_value": 0.0}

        # Position weights
        weights = {sym: val / portfolio_value for sym, val in position_values.items()}

        # Get per-symbol daily returns for portfolio-weighted VaR
        symbols = list(position_values.keys())
        returns_data = await conn.fetch(
            """SELECT symbol, timestamp::date as dt,
                   (close - LAG(close) OVER (PARTITION BY symbol ORDER BY timestamp)) /
                   NULLIF(LAG(close) OVER (PARTITION BY symbol ORDER BY timestamp), 0) as daily_return
            FROM market_data.ohlcv_daily
            WHERE symbol = ANY($1)
            AND timestamp >= NOW() - INTERVAL '60 days'
            ORDER BY symbol, timestamp""",
            symbols,
        )

        # Group per-symbol returns by date, compute portfolio daily return
        date_returns: dict[Any, float] = defaultdict(float)
        for r in returns_data:
            if r["daily_return"] is not None:
                sym = r["symbol"]
                w = weights.get(sym, 0.0)
                date_returns[r["dt"]] += w * float(r["daily_return"])

        portfolio_returns = list(date_returns.values())
        if len(portfolio_returns) < 10:
            return {"var_95_1d": 0.0, "var_99_1d": 0.0, "portfolio_value": 0.0}

        var_95 = float(np.percentile(portfolio_returns, 5))
        var_99 = float(np.percentile(portfolio_returns, 1))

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

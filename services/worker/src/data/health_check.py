"""Startup data health check — runs on every container restart (<30s).

3 fast indexed queries: daily completeness, intraday recency, symbol counts.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DataHealthReport:
    """Result of a startup data health check."""

    check_time: datetime
    daily_symbols: int
    daily_latest: date | None
    daily_oldest: date | None
    intraday_symbols: int
    intraday_latest: date | None
    total_daily: int
    total_1m: int
    needs_backfill: bool
    issues: list[str] = field(default_factory=list)


async def run_health_check(pool) -> DataHealthReport:
    """Quick data completeness check. Runs 2 fast indexed queries.

    Parameters
    ----------
    pool : asyncpg.Pool
        Database connection pool.

    Returns
    -------
    DataHealthReport
        Completeness metrics and any detected issues.
    """
    issues: list[str] = []

    try:
        async with pool.acquire() as conn:
            daily = await conn.fetchrow(
                "SELECT COUNT(DISTINCT symbol) AS n, "
                "MAX(ts)::date AS latest, MIN(ts)::date AS oldest, "
                "COUNT(*) AS total "
                "FROM market_data.ohlcv_daily"
            )
            intra = await conn.fetchrow(
                "SELECT COUNT(DISTINCT symbol) AS n, "
                "MAX(ts)::date AS latest, COUNT(*) AS total "
                "FROM market_data.ohlcv_1m "
                "WHERE ts > NOW() - INTERVAL '7 days'"
            )
    except Exception:
        log.exception("Health check DB queries failed")
        return DataHealthReport(
            check_time=datetime.now(UTC),
            daily_symbols=0, daily_latest=None, daily_oldest=None,
            intraday_symbols=0, intraday_latest=None,
            total_daily=0, total_1m=0,
            needs_backfill=True,
            issues=["Database query failed"],
        )

    ds = daily["n"] or 0
    dl = daily["latest"]
    do = daily["oldest"]
    dt_total = daily["total"] or 0
    ins = intra["n"] or 0
    il = intra["latest"]
    it_total = intra["total"] or 0

    if ds == 0:
        issues.append("No daily OHLCV data — run bulk_historical_download")
    elif ds < 50:
        issues.append(f"Only {ds} symbols have daily data (expected 200+)")

    if dl is not None:
        stale_days = (date.today() - dl).days
        if stale_days > 5:
            issues.append(f"Daily data is {stale_days} days stale (latest={dl})")

    if ins == 0 and dt_total > 0:
        issues.append("No intraday data in last 7 days")

    needs_backfill = ds < 50 or bool(issues)

    return DataHealthReport(
        check_time=datetime.now(UTC),
        daily_symbols=ds,
        daily_latest=dl,
        daily_oldest=do,
        intraday_symbols=ins,
        intraday_latest=il,
        total_daily=dt_total,
        total_1m=it_total,
        needs_backfill=needs_backfill,
        issues=issues,
    )

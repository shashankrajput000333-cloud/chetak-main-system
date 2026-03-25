"""Market-data endpoints -- historical candles, downloads, gap detection, bhavcopy, scanner.

Provides read/write access to the historical data pipeline:
- GET  /candles            -- query pre-aggregated OHLCV candles
- POST /download           -- trigger a broker historical download
- GET  /gaps               -- detect missing candle intervals
- GET  /status             -- pipeline health / latest timestamps
- GET  /bhavcopy           -- daily delivery % data
- GET  /scanner/premarket  -- pre-market scanner results
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from chetak_config_common.clock import IST

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....services.base import MarketDataService
from ...deps import get_db_pool, get_market_data_service

router = APIRouter()
logger = logging.getLogger(__name__)

candle_limiter = rate_limiter.dependency("market_data_candles", max_requests=60, window_seconds=60)
download_limiter = rate_limiter.dependency("market_data_download", max_requests=5, window_seconds=60)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class CandleRow(BaseModel):
    ts: str
    symbol: str
    o: float
    h: float
    l: float
    c: float
    v: int

    model_config = ConfigDict(from_attributes=True)


class CandleResponse(BaseModel):
    symbol: str
    timeframe: str
    count: int
    candles: list[CandleRow]


class DownloadRequest(BaseModel):
    symbol: str
    broker: str = "fyers"
    days: int = 365


class DownloadResponse(BaseModel):
    status: str
    task_id: str | None = None
    message: str = ""


class GapRow(BaseModel):
    ts: str
    symbol: str


class GapResponse(BaseModel):
    symbol: str
    days_scanned: int
    gaps: list[GapRow]
    gap_count: int


class FundamentalResponse(BaseModel):
    symbol: str
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    market_cap: float | None = None
    sector: str = ""
    industry: str = ""
    earnings_date: str | None = None
    dividend_yield: float | None = None
    eps: float | None = None
    book_value: float | None = None
    face_value: float | None = None
    high_52w: float | None = None
    low_52w: float | None = None
    updated_at: str = ""

    model_config = ConfigDict(from_attributes=True)


class PipelineStatus(BaseModel):
    ohlcv_1m_latest_ts: str | None = None
    ohlcv_1m_row_count: int = 0
    ticks_latest_ts: str | None = None
    ticks_row_count: int = 0
    status: str = "ok"


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/candles", response_model=CandleResponse, dependencies=[Depends(require_roles("user", "admin")), Depends(candle_limiter)])
async def get_candles(
    symbol: str = Query(..., description="Instrument symbol, e.g. NSE:RELIANCE-EQ"),
    start: str | None = Query(None, description="Start timestamp ISO-8601 (default: -24h)"),
    end: str | None = Query(None, description="End timestamp ISO-8601 (default: now)"),
    timeframe: str = Query("1m", description="1m | 5m | 15m | 1h | 1d"),
    pool=Depends(get_db_pool),
):
    """Return pre-aggregated OHLCV candles from ohlcv_1m."""
    end_dt = datetime.fromisoformat(end) if end else datetime.now(IST)
    start_dt = datetime.fromisoformat(start) if start else end_dt - timedelta(hours=24)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT ts::text, symbol, o, h, l, c, v
            FROM market_data.ohlcv_1m
            WHERE symbol = $1 AND ts >= $2 AND ts <= $3
            ORDER BY ts
            LIMIT 5000
            """,
            symbol,
            start_dt,
            end_dt,
        )

    candles = [
        CandleRow(
            ts=r["ts"], symbol=r["symbol"],
            o=float(r["o"]), h=float(r["h"]),
            l=float(r["l"]), c=float(r["c"]),
            v=int(r["v"]),
        )
        for r in rows
    ]
    return CandleResponse(symbol=symbol, timeframe=timeframe, count=len(candles), candles=candles)


@router.post("/download", response_model=DownloadResponse, dependencies=[Depends(require_roles("admin")), Depends(download_limiter)])
async def trigger_download(req: DownloadRequest):
    """Enqueue a historical data download via Celery."""
    try:
        from celery import Celery  # noqa: E402 -- local import, worker may not be co-located

        worker_app = Celery("chetak-worker", broker="redis://pulse:6379/0")
        result = worker_app.send_task(
            "worker.download_historical_data",
            kwargs={"symbol": req.symbol, "broker": req.broker, "days": req.days},
            queue="data",
        )
        return DownloadResponse(status="queued", task_id=result.id, message=f"Download queued for {req.symbol}")
    except Exception as exc:
        logger.exception("Failed to enqueue download task")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/gaps", response_model=GapResponse, dependencies=[Depends(require_roles("user", "admin")), Depends(candle_limiter)])
async def detect_gaps(
    symbol: str = Query(..., description="Instrument symbol"),
    days: int = Query(7, ge=1, le=90, description="Number of days to scan"),
    pool=Depends(get_db_pool),
):
    """Detect missing candle intervals for a symbol."""
    end_dt = datetime.now(IST)
    start_dt = end_dt - timedelta(days=days)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            WITH expected AS (
                SELECT generate_series($1::timestamptz, $2::timestamptz, '1 minute'::interval) AS ts
            ),
            actual AS (
                SELECT ts FROM market_data.ohlcv_1m
                WHERE symbol = $3 AND ts >= $1 AND ts <= $2
            )
            SELECT e.ts::text
            FROM expected e
            LEFT JOIN actual a ON e.ts = a.ts
            WHERE a.ts IS NULL
              AND EXTRACT(DOW FROM e.ts) NOT IN (0, 6)
              AND EXTRACT(HOUR FROM e.ts AT TIME ZONE 'Asia/Kolkata') >= 9
              AND EXTRACT(HOUR FROM e.ts AT TIME ZONE 'Asia/Kolkata') < 16
            ORDER BY e.ts
            LIMIT 1000
            """,
            start_dt,
            end_dt,
            symbol,
        )

    gaps = [GapRow(ts=r["ts"], symbol=symbol) for r in rows]
    return GapResponse(symbol=symbol, days_scanned=days, gaps=gaps, gap_count=len(gaps))


@router.get("/status", response_model=PipelineStatus, dependencies=[Depends(require_roles("user", "admin"))])
async def pipeline_status(pool=Depends(get_db_pool)):
    """Return latest timestamps and row counts for market data tables."""
    async with pool.acquire() as conn:
        ohlcv_row = await conn.fetchrow(
            "SELECT MAX(ts)::text AS latest, COUNT(*)::int AS cnt FROM market_data.ohlcv_1m"
        )
        ticks_row = await conn.fetchrow(
            "SELECT MAX(timestamp)::text AS latest, COUNT(*)::int AS cnt FROM market_data.historical_ticks"
        )

    return PipelineStatus(
        ohlcv_1m_latest_ts=ohlcv_row["latest"] if ohlcv_row else None,
        ohlcv_1m_row_count=ohlcv_row["cnt"] if ohlcv_row else 0,
        ticks_latest_ts=ticks_row["latest"] if ticks_row else None,
        ticks_row_count=ticks_row["cnt"] if ticks_row else 0,
    )


@router.get("/fundamentals/{symbol}", response_model=FundamentalResponse, dependencies=[Depends(require_roles("user", "admin"))])
async def get_fundamentals(symbol: str, pool=Depends(get_db_pool)):
    """Return fundamental data for a symbol (PE, market cap, sector, etc.)."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM fundamental_data WHERE symbol = $1", symbol,
        )

    if not row:
        raise HTTPException(status_code=404, detail=f"No fundamental data for {symbol}")

    return FundamentalResponse(
        symbol=row["symbol"],
        pe_ratio=float(row["pe_ratio"]) if row.get("pe_ratio") else None,
        pb_ratio=float(row["pb_ratio"]) if row.get("pb_ratio") else None,
        market_cap=float(row["market_cap"]) if row.get("market_cap") else None,
        sector=row.get("sector", ""),
        industry=row.get("industry", ""),
        earnings_date=str(row["earnings_date"]) if row.get("earnings_date") else None,
        dividend_yield=float(row["dividend_yield"]) if row.get("dividend_yield") else None,
        eps=float(row["eps"]) if row.get("eps") else None,
        book_value=float(row["book_value"]) if row.get("book_value") else None,
        face_value=float(row["face_value"]) if row.get("face_value") else None,
        high_52w=float(row["high_52w"]) if row.get("high_52w") else None,
        low_52w=float(row["low_52w"]) if row.get("low_52w") else None,
        updated_at=str(row.get("updated_at", "")),
    )


# ---------------------------------------------------------------------------
# v3.0 Dashboard Endpoints — Bhavcopy + Scanner
# ---------------------------------------------------------------------------


class BhavcopyEntry(BaseModel):
    symbol: str
    delivery_pct: float = 0.0
    total_traded_qty: int = 0
    delivered_qty: int = 0
    close: float = 0.0
    change_pct: float = 0.0


class BhavcopyResponse(BaseModel):
    date: str = ""
    entries: list[BhavcopyEntry] = []


@router.get(
    "/bhavcopy",
    response_model=BhavcopyResponse,
    dependencies=[Depends(require_roles("admin", "trader")), Depends(candle_limiter)],
)
async def get_bhavcopy(
    date: str | None = Query(None, description="Date YYYY-MM-DD (default: today)"),
    svc: MarketDataService = Depends(get_market_data_service),
):
    """Get bhavcopy delivery % data from Redis DB 3."""
    data = await svc.get_bhavcopy(date)
    target_date = data.get("date", date or "")
    entries = [
        BhavcopyEntry(
            symbol=e.get("symbol", ""),
            delivery_pct=round(float(e.get("delivery_pct", 0.0)), 2),
            total_traded_qty=int(e.get("total_traded_qty", 0)),
            delivered_qty=int(e.get("delivered_qty", 0)),
            close=round(float(e.get("close", 0.0)), 2),
            change_pct=round(float(e.get("change_pct", 0.0)), 2),
        )
        for e in data.get("entries", []) if isinstance(e, dict)
    ]
    return BhavcopyResponse(date=target_date, entries=entries)


class ScannerResult(BaseModel):
    symbol: str
    signal_type: str = ""
    score: float = 0.0
    reason: str = ""
    gap_pct: float = 0.0


class ScannerPremarketResponse(BaseModel):
    date: str = ""
    results: list[ScannerResult] = []
    scan_time: str = ""


@router.get(
    "/scanner/premarket",
    response_model=ScannerPremarketResponse,
    dependencies=[Depends(require_roles("admin", "trader")), Depends(candle_limiter)],
)
async def get_premarket_scanner(
    date: str | None = Query(None, description="Date YYYY-MM-DD (default: today)"),
    svc: MarketDataService = Depends(get_market_data_service),
):
    """Get pre-market scanner results from Redis DB 3."""
    data = await svc.get_premarket_scanner(date)
    target_date = data.get("date", date or "")
    signals = data.get("signals", [])
    results = [
        ScannerResult(
            symbol=r.get("symbol", ""),
            signal_type=r.get("signal_type", r.get("type", "")),
            score=round(float(r.get("score", 0.0)), 3),
            reason=r.get("reason", ""),
            gap_pct=round(float(r.get("gap_pct", 0.0)), 2),
        )
        for r in signals if isinstance(r, dict)
    ]
    return ScannerPremarketResponse(date=target_date, results=results)


# ---------------------------------------------------------------------------
# Data Catalog — What the vault contains (Sprint 8+)
# ---------------------------------------------------------------------------


class VaultSummaryItem(BaseModel):
    resolution: str
    symbols: int = 0
    earliest_date: str | None = None
    latest_date: str | None = None
    total_rows: int = 0
    current_count: int = 0
    outdated_count: int = 0


class DataCatalogResponse(BaseModel):
    """Complete inventory of what data the vault contains."""

    summary: list[VaultSummaryItem] = []
    total_symbols: int = 0
    total_rows: int = 0
    total_resolutions: int = 0


@router.get(
    "/catalog",
    response_model=DataCatalogResponse,
    dependencies=[Depends(require_roles("user", "admin"))],
)
async def get_data_catalog(pool=Depends(get_db_pool)):
    """Return complete data inventory — symbols, timeframes, date ranges.

    Queries data_sync_metadata + vault_summary view to show exactly
    what the database contains. Essential for quant systems to know
    their data coverage before running backtests or ML training.
    """
    async with pool.acquire() as conn:
        # Try the vault_summary view first (created in init.sql)
        try:
            rows = await conn.fetch(
                """SELECT resolution,
                    COUNT(DISTINCT symbol) AS symbols,
                    MIN(first_date)::text AS earliest_date,
                    MAX(last_date)::text AS latest_date,
                    SUM(row_count)::int AS total_rows,
                    COUNT(CASE WHEN (CURRENT_DATE - last_date) <= 2 THEN 1 END) AS current_count,
                    COUNT(CASE WHEN (CURRENT_DATE - last_date) > 7 THEN 1 END) AS outdated_count
                FROM market_data.data_sync_metadata
                GROUP BY resolution
                ORDER BY resolution"""
            )
        except Exception:
            # View may not exist yet (pre-migration)
            rows = []

        total_symbols = await conn.fetchval(
            "SELECT COUNT(DISTINCT symbol) FROM market_data.data_sync_metadata"
        ) or 0
        total_rows = await conn.fetchval(
            "SELECT SUM(row_count) FROM market_data.data_sync_metadata"
        ) or 0

    summary = [
        VaultSummaryItem(
            resolution=r["resolution"],
            symbols=r["symbols"],
            earliest_date=r["earliest_date"],
            latest_date=r["latest_date"],
            total_rows=r["total_rows"] or 0,
            current_count=r["current_count"],
            outdated_count=r["outdated_count"],
        )
        for r in rows
    ]

    return DataCatalogResponse(
        summary=summary,
        total_symbols=total_symbols,
        total_rows=total_rows,
        total_resolutions=len(summary),
    )

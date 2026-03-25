"""Reporting endpoints -- trade export, P&L, tax summary, margin."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....reporting.margin_report import MarginUtilizationReport
from ....reporting.pnl_statement import PnLStatementGenerator
from ....reporting.tax_computation import TaxComputationHelper
from ....reporting.trade_export import TradeExporter
from ....repositories.base import MarginSnapshotRepository, TradeLogRepository
from ...deps import get_margin_snapshot_repo, get_trade_log_repo

router = APIRouter()
report_limiter = rate_limiter.dependency("reporting_query", max_requests=10, window_seconds=60)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class PnLEntry(BaseModel):
    symbol: str
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    charges: float = 0.0


class PnLResponse(BaseModel):
    total_realized: float = 0.0
    total_unrealized: float = 0.0
    total_charges: float = 0.0
    entries: list[PnLEntry] = []


class TaxCategory(BaseModel):
    category: str
    gross_pnl: float = 0.0
    net_pnl: float = 0.0
    tax_amount: float = 0.0
    tax_rate_pct: float = 0.0


class TaxSummaryResponse(BaseModel):
    financial_year: str = ""
    categories: list[TaxCategory] = []
    total_tax: float = 0.0
    total_net_pnl: float = 0.0


class MarginSnapshotEntry(BaseModel):
    timestamp: str = ""
    used_margin: float = 0.0
    available_margin: float = 0.0
    utilization_pct: float = 0.0


class MarginResponse(BaseModel):
    peak_utilization_pct: float = 0.0
    avg_utilization_pct: float = 0.0
    snapshots: list[MarginSnapshotEntry] = []
    breach_count: int = 0


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/trades/export")
async def export_trades(
    start_date: str | None = None,
    end_date: str | None = None,
    strategy_id: str | None = None,
    symbol: str | None = None,
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(report_limiter),
    trade_repo: TradeLogRepository = Depends(get_trade_log_repo),
):
    """Export trade log as CSV download."""
    trades = await trade_repo.list_trades(
        symbol=symbol, strategy_id=strategy_id, limit=10_000,
    )
    exporter = TradeExporter(trades=trades)
    if start_date and end_date:
        exporter = exporter.filter_by_date_range(start_date, end_date)
    csv_bytes = exporter.to_csv_bytes()
    return StreamingResponse(
        iter([csv_bytes]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=trades.csv"},
    )


@router.get("/pnl", response_model=PnLResponse)
async def get_pnl(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(report_limiter),
    trade_repo: TradeLogRepository = Depends(get_trade_log_repo),
):
    """Get P&L statement (realized + unrealized) from trade_log."""
    trades = await trade_repo.list_trades(limit=10_000)
    generator = PnLStatementGenerator()
    for t in trades:
        side = (t.side or "").upper()
        ts = str(t.timestamp or t.created_at or "")
        charges = t.total_charges or 0.0
        if side == "BUY":
            generator.add_buy(
                t.symbol, ts, t.fill_price, t.quantity,
                charges=charges, strategy_id=t.strategy_id,
            )
        elif side == "SELL":
            generator.add_sell(
                t.symbol, ts, t.fill_price, t.quantity,
                charges=charges, strategy_id=t.strategy_id,
            )
    statement = generator.generate()
    entries = [
        PnLEntry(
            symbol=sym, realized_pnl=pnl,
        )
        for sym, pnl in statement.by_symbol.items()
    ]
    return PnLResponse(
        total_realized=statement.total_realized_pnl,
        total_unrealized=statement.total_unrealized_pnl,
        total_charges=statement.total_charges,
        entries=entries,
    )


@router.get("/tax-summary", response_model=TaxSummaryResponse)
async def get_tax_summary(
    financial_year: str = "",
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(report_limiter),
    trade_repo: TradeLogRepository = Depends(get_trade_log_repo),
):
    """Get tax computation summary (STCG/LTCG/speculative) from trade_log."""
    helper = TaxComputationHelper(financial_year=financial_year)

    # Load completed trades and feed into tax computation
    trades = await trade_repo.list_trades(limit=10_000)
    # Group buys and sells by order_id to build matched trade pairs
    buys: dict[str, list] = {}
    sells: dict[str, list] = {}
    for t in trades:
        side = (t.side or "").upper()
        if side == "BUY":
            buys.setdefault(t.symbol, []).append(t)
        elif side == "SELL":
            sells.setdefault(t.symbol, []).append(t)

    # FIFO match per symbol and feed into tax helper
    from datetime import datetime as _dt

    for sym, sell_list in sells.items():
        buy_list = buys.get(sym, [])
        # Copy quantities to avoid mutating original TradeLogRecords
        buy_remaining = [b.quantity for b in buy_list]
        buy_idx = 0
        for s in sell_list:
            remaining = s.quantity
            while remaining > 0 and buy_idx < len(buy_list):
                avail = buy_remaining[buy_idx]
                if avail <= 0:
                    buy_idx += 1
                    continue
                b = buy_list[buy_idx]
                match_qty = min(remaining, avail)
                buy_ts = str(b.timestamp or b.created_at or "")
                sell_ts = str(s.timestamp or s.created_at or "")
                buy_value = float(b.fill_price) * match_qty
                sell_value = float(s.fill_price) * match_qty
                charges = float(b.total_charges or 0.0) + float(s.total_charges or 0.0)
                holding = 0
                if buy_ts and sell_ts and buy_ts != "None" and sell_ts != "None":
                    try:
                        bd = _dt.fromisoformat(buy_ts[:10])
                        sd = _dt.fromisoformat(sell_ts[:10])
                        holding = (sd - bd).days
                    except (ValueError, TypeError):
                        pass
                helper.add_equity_trade(
                    symbol=sym, buy_date=buy_ts, sell_date=sell_ts,
                    buy_value=buy_value, sell_value=sell_value,
                    charges=charges, holding_days=holding,
                    is_intraday=(holding == 0),
                )
                remaining -= match_qty
                buy_remaining[buy_idx] -= match_qty
                if buy_remaining[buy_idx] <= 0:
                    buy_idx += 1

    summary = helper.compute()
    categories = [
        TaxCategory(
            category="STCG", gross_pnl=summary.stcg_total_profit,
            net_pnl=summary.stcg_net, tax_amount=summary.stcg_tax,
            tax_rate_pct=TaxComputationHelper.STCG_RATE * 100,
        ),
        TaxCategory(
            category="LTCG", gross_pnl=summary.ltcg_total_profit,
            net_pnl=summary.ltcg_net, tax_amount=summary.ltcg_tax,
            tax_rate_pct=TaxComputationHelper.LTCG_RATE * 100,
        ),
        TaxCategory(
            category="Speculative (Intraday)", gross_pnl=summary.spec_profit,
            net_pnl=summary.spec_net, tax_amount=0.0,
            tax_rate_pct=0.0,
        ),
    ]
    return TaxSummaryResponse(
        financial_year=financial_year,
        categories=[c for c in categories if c.gross_pnl != 0 or c.net_pnl != 0],
        total_tax=summary.total_estimated_tax,
        total_net_pnl=summary.stcg_net + summary.ltcg_net + summary.spec_net,
    )


@router.get("/margin", response_model=MarginResponse)
async def get_margin(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(report_limiter),
    margin_repo: MarginSnapshotRepository = Depends(get_margin_snapshot_repo),
):
    """Get margin utilization report."""
    snapshots = await margin_repo.list_recent(limit=500)
    report_gen = MarginUtilizationReport()
    # Add snapshots to the generator; mock returns dicts but prod returns MarginSnapshot
    for snap in snapshots:
        from ....reporting.margin_report import MarginSnapshot as MSnap
        if isinstance(snap, dict):
            report_gen.add_snapshot(MSnap(**snap))
        else:
            report_gen.add_snapshot(snap)
    report = report_gen.generate()
    return MarginResponse(
        peak_utilization_pct=report.peak_utilization_pct,
        avg_utilization_pct=report.avg_utilization_pct,
        breach_count=len(report.breaches),
    )


# ---------------------------------------------------------------------------
# Daily Report (JSON) -- Sprint 5
# ---------------------------------------------------------------------------


class DailyReportResponse(BaseModel):
    """Structured daily trading report — replaces Telegram-only narrative."""

    date: str = ""
    pnl: dict = {}
    trades: int = 0
    orders: int = 0
    active_strategies: int = 0
    strategies: list[dict] = []
    top_movers: dict = {}
    positions: list[dict] = []
    positions_count: int = 0
    meta: dict = {}


@router.get("/daily", response_model=DailyReportResponse)
async def get_daily_report(
    date: str | None = Query(
        None,
        description="Date in YYYY-MM-DD format. Defaults to today (IST).",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    ),
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(report_limiter),
):
    """Get structured daily performance report.

    Sources all data from DB (persistent — works after market hours).
    This is the JSON version of the daily_narrative Celery task.
    """
    import asyncio as _asyncio
    from datetime import date as _date, datetime as _dt

    from chetak_config_common.clock import IST

    if date is None:
        target = _dt.now(IST).date()
    else:
        target = _date.fromisoformat(date)

    try:
        # Import the JSON builder from worker's daily_narrative
        # NOTE: In Docker this runs in the backend container, NOT worker.
        # We duplicate the DB query logic to avoid cross-container imports.
        # The query pattern is identical to daily_narrative._build_narrative_json().
        from ....repositories.postgres import PostgresRepository

        repo = PostgresRepository.__new__(PostgresRepository)

        # Simple inline query — avoids importing worker code in backend
        from ....core.database import get_pool
        pool = get_pool()
        async with pool.acquire() as conn:
            pnl_row = await conn.fetchrow(
                """SELECT
                    COALESCE(SUM(
                        CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                             ELSE -fill_price_paisa * quantity END
                    ), 0) / 100.0 AS day_pnl,
                    COUNT(DISTINCT order_id) AS trade_count
                FROM fills WHERE timestamp::date = $1""",
                target,
            )
            day_pnl = float(pnl_row["day_pnl"]) if pnl_row else 0.0
            trade_count = int(pnl_row["trade_count"]) if pnl_row else 0

            strat_rows = await conn.fetch(
                """SELECT
                    COALESCE(s.name, f.strategy_id, 'unknown') AS strategy_name,
                    COUNT(DISTINCT f.order_id) AS trades,
                    SUM(CASE WHEN f.side='SELL' THEN f.fill_price_paisa * f.quantity
                             ELSE -f.fill_price_paisa * f.quantity END) / 100.0 AS pnl,
                    COUNT(DISTINCT CASE
                        WHEN f.side='SELL' AND f.fill_price_paisa > 0 THEN f.order_id
                    END) AS wins,
                    COUNT(DISTINCT CASE WHEN f.side='SELL' THEN f.order_id END) AS sells
                FROM fills f
                LEFT JOIN strategies s ON f.strategy_id = s.strategy_id
                WHERE f.timestamp::date = $1
                GROUP BY COALESCE(s.name, f.strategy_id, 'unknown')
                ORDER BY pnl DESC""",
                target,
            )

            symbol_rows = await conn.fetch(
                """SELECT symbol,
                    SUM(CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                             ELSE -fill_price_paisa * quantity END) / 100.0 AS pnl
                FROM fills WHERE timestamp::date = $1
                GROUP BY symbol ORDER BY pnl DESC""",
                target,
            )

            order_count = await conn.fetchval(
                "SELECT COUNT(*) FROM orders WHERE created_at::date = $1", target,
            ) or 0

            active_count = await conn.fetchval(
                "SELECT COUNT(*) FROM strategies WHERE is_active = TRUE",
            ) or 0

        strategies = [
            {
                "name": r["strategy_name"],
                "trades": int(r["trades"]),
                "pnl": round(float(r["pnl"]), 2),
                "win_rate": round(100 * int(r["wins"]) / max(int(r["sells"]), 1), 1),
            }
            for r in strat_rows
        ]

        symbols = [{"symbol": r["symbol"], "pnl": round(float(r["pnl"]), 2)} for r in symbol_rows]

        from ...schemas.common import build_response_meta

        meta = build_response_meta()

        return DailyReportResponse(
            date=target.isoformat(),
            pnl={"today": round(day_pnl, 2)},
            trades=trade_count,
            orders=order_count,
            active_strategies=active_count,
            strategies=strategies,
            top_movers={
                "best": symbols[0] if symbols else None,
                "worst": symbols[-1] if len(symbols) > 1 else None,
            },
            positions_count=0,
            meta=meta.model_dump(),
        )
    except Exception:
        logger.exception("Failed to generate daily report")
        from ...schemas.common import build_response_meta

        meta = build_response_meta()
        return DailyReportResponse(
            date=date or "",
            meta=meta.model_dump(),
        )

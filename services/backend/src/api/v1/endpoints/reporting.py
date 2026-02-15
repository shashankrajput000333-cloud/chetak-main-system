"""Reporting endpoints -- trade export, P&L, tax summary, margin."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....reporting.trade_export import TradeExporter
from ....reporting.pnl_statement import PnLStatementGenerator
from ....reporting.tax_computation import TaxComputationHelper
from ....reporting.margin_report import MarginUtilizationReport
from ...deps import get_trade_log_repo, get_margin_snapshot_repo
from ....repositories.postgres import PgTradeLogRepository, PgMarginSnapshotRepository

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
    trade_repo: PgTradeLogRepository = Depends(get_trade_log_repo),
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
    trade_repo: PgTradeLogRepository = Depends(get_trade_log_repo),
):
    """Get P&L statement (realized + unrealized)."""
    # PnLStatementGenerator builds via add_buy/add_sell; with no trades
    # loaded yet, it returns an empty statement.
    generator = PnLStatementGenerator()
    statement = generator.generate()
    return PnLResponse(
        total_realized=statement.total_realized_pnl,
        total_unrealized=statement.total_unrealized_pnl,
        total_charges=statement.total_charges,
    )


@router.get("/tax-summary", response_model=TaxSummaryResponse)
async def get_tax_summary(
    financial_year: str = "",
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(report_limiter),
):
    """Get tax computation summary (STCG/LTCG/speculative)."""
    helper = TaxComputationHelper(financial_year=financial_year)
    summary = helper.compute()
    categories = [
        TaxCategory(
            category=cat.category, gross_pnl=cat.gross_pnl,
            net_pnl=cat.net_pnl, tax_amount=cat.tax_amount,
            tax_rate_pct=cat.tax_rate_pct,
        )
        for cat in getattr(summary, "categories", [])
    ]
    return TaxSummaryResponse(
        financial_year=financial_year,
        categories=categories,
        total_tax=getattr(summary, "total_tax", 0.0),
        total_net_pnl=getattr(summary, "total_net_pnl", 0.0),
    )


@router.get("/margin", response_model=MarginResponse)
async def get_margin(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(report_limiter),
    margin_repo: PgMarginSnapshotRepository = Depends(get_margin_snapshot_repo),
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

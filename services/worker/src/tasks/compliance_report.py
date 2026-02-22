"""Compliance report generator -- weekly SEBI compliance reporting.

Generates automated compliance reports from audit_log and order data:
- OTR (Order-to-Trade Ratio) summary per algo
- Order quality metrics (rejection rate, duplicate rate, cancel rate)
- Risk events and kill switch activations
- Execution quality (slippage analysis, fill rates)
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta

from ..celery_app import app
from ..config import WorkerConfig
from ..db import create_worker_pool
from .notification_tasks import _dispatch_all_channels

logger = logging.getLogger(__name__)


async def _generate_report(config: WorkerConfig, period_days: int) -> dict:
    """Build compliance report from DB queries."""
    pool = await create_worker_pool(config)
    try:
        async with pool.acquire() as conn:
            start_date = date.today() - timedelta(days=period_days)

            # --- OTR per algo ---
            otr_rows = await conn.fetch(
                """SELECT
                    COALESCE(o.algo_id, 'UNTAGGED') AS algo_id,
                    COUNT(o.order_id) AS order_count,
                    COUNT(DISTINCT f.order_id) AS trade_count
                FROM orders o
                LEFT JOIN fills f ON o.order_id = f.order_id
                WHERE o.created_at::date >= $1
                GROUP BY COALESCE(o.algo_id, 'UNTAGGED')
                ORDER BY order_count DESC""",
                start_date,
            )
            otr_summary = []
            otr_breaches = 0
            for row in otr_rows:
                orders = int(row["order_count"])
                trades = int(row["trade_count"])
                otr = round(orders / max(trades, 1), 2)
                breached = otr > 50
                if breached:
                    otr_breaches += 1
                otr_summary.append({
                    "algo_id": row["algo_id"],
                    "orders": orders,
                    "trades": trades,
                    "otr": otr,
                    "breached": breached,
                })

            # --- Order quality ---
            quality_row = await conn.fetchrow(
                """SELECT
                    COUNT(*) AS total_orders,
                    COUNT(CASE WHEN status = 'rejected' THEN 1 END) AS rejected,
                    COUNT(CASE WHEN status = 'cancelled' THEN 1 END) AS cancelled,
                    COUNT(CASE WHEN status = 'filled' THEN 1 END) AS filled,
                    COUNT(CASE WHEN status = 'error' THEN 1 END) AS errors
                FROM orders WHERE created_at::date >= $1""",
                start_date,
            )
            total_orders = int(quality_row["total_orders"]) if quality_row else 0
            rejection_rate = round(100 * int(quality_row["rejected"] or 0) / max(total_orders, 1), 1)
            cancel_rate = round(100 * int(quality_row["cancelled"] or 0) / max(total_orders, 1), 1)
            fill_rate = round(100 * int(quality_row["filled"] or 0) / max(total_orders, 1), 1)
            error_rate = round(100 * int(quality_row["errors"] or 0) / max(total_orders, 1), 1)

            # --- Risk events ---
            risk_events = await conn.fetch(
                """SELECT action, details, created_at::text AS ts
                FROM audit_log
                WHERE action LIKE 'risk%%'
                  AND created_at::date >= $1
                ORDER BY created_at DESC
                LIMIT 50""",
                start_date,
            )

            # --- Kill switch log ---
            kill_events = await conn.fetch(
                """SELECT action, details, username, created_at::text AS ts
                FROM audit_log
                WHERE action LIKE 'kill_switch%%'
                  AND created_at::date >= $1
                ORDER BY created_at DESC""",
                start_date,
            )

            # --- Execution quality: avg slippage ---
            slippage_row = await conn.fetchrow(
                """SELECT
                    AVG(ABS(slippage_paisa)) / 100.0 AS avg_slippage,
                    MAX(ABS(slippage_paisa)) / 100.0 AS max_slippage,
                    COUNT(*) AS fill_count
                FROM fills WHERE timestamp::date >= $1""",
                start_date,
            )
            avg_slippage = float(slippage_row["avg_slippage"] or 0) if slippage_row else 0.0
            max_slippage = float(slippage_row["max_slippage"] or 0) if slippage_row else 0.0
            fill_count = int(slippage_row["fill_count"] or 0) if slippage_row else 0

    finally:
        await pool.close()

    report = {
        "period_days": period_days,
        "start_date": str(start_date),
        "end_date": str(date.today()),
        "otr_summary": otr_summary,
        "otr_breaches": otr_breaches,
        "order_quality": {
            "total_orders": total_orders,
            "rejection_rate_pct": rejection_rate,
            "cancel_rate_pct": cancel_rate,
            "fill_rate_pct": fill_rate,
            "error_rate_pct": error_rate,
        },
        "risk_events_count": len(risk_events),
        "risk_events": [dict(r) for r in risk_events[:10]],
        "kill_switch_events": [dict(r) for r in kill_events],
        "execution_quality": {
            "fill_count": fill_count,
            "avg_slippage_inr": round(avg_slippage, 2),
            "max_slippage_inr": round(max_slippage, 2),
        },
    }

    return report


def _format_telegram(report: dict) -> str:
    """Format compliance report as Telegram HTML."""
    lines = [
        f"<b>COMPLIANCE REPORT</b> ({report['start_date']} to {report['end_date']})",
        "",
        "<b>OTR SUMMARY:</b>",
    ]
    for entry in report["otr_summary"][:5]:
        flag = " BREACH" if entry["breached"] else ""
        lines.append(
            f"  {entry['algo_id']}: {entry['otr']} "
            f"({entry['orders']} orders / {entry['trades']} trades){flag}"
        )
    if report["otr_breaches"]:
        lines.append(f"  <b>BREACHES: {report['otr_breaches']}</b>")

    q = report["order_quality"]
    lines.extend([
        "",
        "<b>ORDER QUALITY:</b>",
        f"  Total: {q['total_orders']} | Fill rate: {q['fill_rate_pct']}%",
        f"  Rejection: {q['rejection_rate_pct']}% | Cancel: {q['cancel_rate_pct']}%",
        f"  Errors: {q['error_rate_pct']}%",
    ])

    if report["risk_events_count"]:
        lines.extend(["", f"<b>RISK EVENTS:</b> {report['risk_events_count']} in period"])
        for evt in report["risk_events"][:3]:
            lines.append(f"  - {evt['action']}: {evt.get('details', '')[:80]}")

    if report["kill_switch_events"]:
        lines.extend(["", f"<b>KILL SWITCH:</b> {len(report['kill_switch_events'])} events"])
        for evt in report["kill_switch_events"][:3]:
            lines.append(f"  - {evt['action']} by {evt.get('username', '?')} at {evt['ts']}")

    ex = report["execution_quality"]
    lines.extend([
        "",
        "<b>EXECUTION QUALITY:</b>",
        f"  Fills: {ex['fill_count']} | Avg slippage: Rs.{ex['avg_slippage_inr']}",
        f"  Max slippage: Rs.{ex['max_slippage_inr']}",
    ])

    return "\n".join(lines)


@app.task(name="worker.generate_compliance_report")
def generate_compliance_report(period_days: int = 7) -> dict:
    """Generate SEBI compliance report and send via all channels."""
    logger.info("Generating compliance report for last %d days...", period_days)
    config = WorkerConfig()

    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        report = loop.run_until_complete(_generate_report(config, period_days))
    except Exception:
        logger.exception("Failed to generate compliance report")
        return {"status": "failed", "error": "report generation failed"}

    telegram_msg = _format_telegram(report)
    _dispatch_all_channels(
        telegram_msg,
        f"[COMPLIANCE] Weekly Report ({report['start_date']} to {report['end_date']})",
        f"<h2>Compliance Report</h2><pre>{telegram_msg}</pre>",
    )

    logger.info("Compliance report dispatched (OTR breaches: %d)", report["otr_breaches"])
    return {"status": "sent", "report": report}

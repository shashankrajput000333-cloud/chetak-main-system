"""Daily performance narrative -- rich strategy-attributed EOD report via Telegram.

Generates a comprehensive daily trading report with:
- Strategy-level P&L attribution and win rates
- Top gaining/losing symbols
- Risk snapshot (margin utilization, OTR, max drawdown)
- Open position summary
- Comparison to previous day and month-to-date
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date

from ..celery_app import app
from ..config import WorkerConfig
from ..db import create_worker_pool
from .notification_tasks import send_telegram

logger = logging.getLogger(__name__)


def _fmt_inr(value: float) -> str:
    """Format INR value with sign and commas."""
    sign = "+" if value >= 0 else ""
    return f"{sign}Rs.{value:,.2f}"


async def _build_narrative(config: WorkerConfig) -> str:
    """Query DB and build the narrative HTML message."""
    pool = await create_worker_pool(config)
    try:
        async with pool.acquire() as conn:
            # --- Day P&L and trade count ---
            pnl_row = await conn.fetchrow(
                """SELECT
                    COALESCE(SUM(
                        CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                             ELSE -fill_price_paisa * quantity END
                    ), 0) / 100.0 AS day_pnl,
                    COUNT(DISTINCT order_id) AS trade_count,
                    COUNT(DISTINCT CASE WHEN side='BUY' THEN order_id END) AS buy_count,
                    COUNT(DISTINCT CASE WHEN side='SELL' THEN order_id END) AS sell_count
                FROM fills WHERE timestamp::date = CURRENT_DATE"""
            )
            day_pnl = float(pnl_row["day_pnl"]) if pnl_row else 0.0
            trade_count = int(pnl_row["trade_count"]) if pnl_row else 0

            # --- Previous day P&L for comparison ---
            prev_row = await conn.fetchrow(
                """SELECT COALESCE(SUM(
                    CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                         ELSE -fill_price_paisa * quantity END
                ), 0) / 100.0 AS prev_pnl
                FROM fills WHERE timestamp::date = CURRENT_DATE - INTERVAL '1 day'"""
            )
            prev_pnl = float(prev_row["prev_pnl"]) if prev_row else 0.0

            # --- MTD P&L ---
            mtd_row = await conn.fetchrow(
                """SELECT COALESCE(SUM(
                    CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                         ELSE -fill_price_paisa * quantity END
                ), 0) / 100.0 AS mtd_pnl
                FROM fills
                WHERE timestamp >= date_trunc('month', CURRENT_DATE)"""
            )
            mtd_pnl = float(mtd_row["mtd_pnl"]) if mtd_row else 0.0

            # --- Strategy breakdown ---
            strat_rows = await conn.fetch(
                """SELECT
                    COALESCE(s.name, f.strategy_id, 'unknown') AS strategy_name,
                    COUNT(DISTINCT f.order_id) AS trades,
                    SUM(CASE WHEN f.side='SELL' THEN f.fill_price_paisa * f.quantity
                             ELSE -f.fill_price_paisa * f.quantity END) / 100.0 AS pnl,
                    COUNT(DISTINCT CASE
                        WHEN f.side='SELL'
                         AND f.fill_price_paisa * f.quantity > 0 THEN f.order_id
                    END) AS wins,
                    COUNT(DISTINCT CASE WHEN f.side='SELL' THEN f.order_id END) AS sell_trades
                FROM fills f
                LEFT JOIN strategies s ON f.strategy_id = s.strategy_id
                WHERE f.timestamp::date = CURRENT_DATE
                GROUP BY COALESCE(s.name, f.strategy_id, 'unknown')
                ORDER BY pnl DESC"""
            )

            # --- Top movers (by symbol P&L) ---
            symbol_rows = await conn.fetch(
                """SELECT symbol,
                    SUM(CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                             ELSE -fill_price_paisa * quantity END) / 100.0 AS pnl
                FROM fills WHERE timestamp::date = CURRENT_DATE
                GROUP BY symbol
                ORDER BY pnl DESC"""
            )

            # --- Open positions ---
            open_pos = await conn.fetch(
                """SELECT symbol, current_qty, avg_entry_price_paisa / 100.0 AS avg_price
                FROM positions WHERE current_qty != 0
                ORDER BY ABS(current_qty) DESC LIMIT 10"""
            )

            # --- Risk: margin utilization ---
            margin_row = await conn.fetchrow(
                """SELECT utilization_pct, total_used, total_available
                FROM margin_snapshots
                WHERE timestamp::date = CURRENT_DATE
                ORDER BY timestamp DESC LIMIT 1"""
            )

            # --- Risk: OTR ---
            otr_row = await conn.fetchrow(
                """SELECT COUNT(*) AS order_count
                FROM orders WHERE created_at::date = CURRENT_DATE"""
            )
            order_count = int(otr_row["order_count"]) if otr_row else 0
            otr_value = round(order_count / max(trade_count, 1), 1)

            # --- Risk breaches today ---
            breach_count = await conn.fetchval(
                """SELECT COUNT(*) FROM audit_log
                WHERE event_type LIKE 'risk%' AND created_at::date = CURRENT_DATE"""
            ) or 0

    finally:
        await pool.close()

    # --- Build message ---
    today = date.today()
    lines = [
        f"<b>DAILY PERFORMANCE REPORT</b> -- {today.strftime('%a %d %b %Y')}",
        "",
        f"<b>P&L:</b> {_fmt_inr(day_pnl)}",
        f"<b>vs Previous:</b> {_fmt_inr(day_pnl - prev_pnl)} change",
        f"<b>MTD:</b> {_fmt_inr(mtd_pnl)} | <b>Trades:</b> {trade_count}",
    ]

    # Strategy breakdown
    if strat_rows:
        lines.append("")
        lines.append("<b>STRATEGY BREAKDOWN:</b>")
        for row in strat_rows:
            pnl = float(row["pnl"])
            trades = int(row["trades"])
            sells = int(row["sell_trades"])
            wins = int(row["wins"])
            win_rate = round(100 * wins / max(sells, 1))
            lines.append(
                f"  {row['strategy_name']}: {_fmt_inr(pnl)} "
                f"({win_rate}% win, {trades} trades)"
            )

    # Top movers
    if symbol_rows:
        lines.append("")
        lines.append("<b>TOP MOVERS:</b>")
        if len(symbol_rows) >= 1:
            best = symbol_rows[0]
            lines.append(f"  Best: {best['symbol']} {_fmt_inr(float(best['pnl']))}")
        if len(symbol_rows) >= 2:
            worst = symbol_rows[-1]
            lines.append(f"  Worst: {worst['symbol']} {_fmt_inr(float(worst['pnl']))}")

    # Risk snapshot
    lines.append("")
    lines.append("<b>RISK SNAPSHOT:</b>")
    if margin_row:
        lines.append(f"  Margin used: {float(margin_row['utilization_pct']):.0f}% | OTR: {otr_value} (limit 50)")
    else:
        lines.append(f"  OTR: {otr_value} (limit 50)")
    if breach_count:
        lines.append(f"  Risk breaches today: {breach_count}")

    # Open positions
    lines.append("")
    lines.append(f"<b>Open positions:</b> {len(open_pos)}")
    for pos in open_pos[:5]:
        lines.append(f"  - {pos['symbol']} {pos['current_qty']}qty @ Rs.{float(pos['avg_price']):,.2f}")

    return "\n".join(lines)


async def _build_narrative_json(config: WorkerConfig, target_date: date | None = None) -> dict:
    """Build a JSON report dict with all narrative data — for API consumption.

    Returns structured data instead of HTML string, enabling:
    - GET /api/v1/reports/daily endpoint
    - File archival to /var/reports/daily/{date}.json
    - Frontend Reports page rendering
    """
    pool = await create_worker_pool(config)
    today_val = target_date or date.today()
    try:
        async with pool.acquire() as conn:
            pnl_row = await conn.fetchrow(
                """SELECT
                    COALESCE(SUM(
                        CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                             ELSE -fill_price_paisa * quantity END
                    ), 0) / 100.0 AS day_pnl,
                    COUNT(DISTINCT order_id) AS trade_count
                FROM fills WHERE timestamp::date = $1""",
                today_val,
            )
            day_pnl = float(pnl_row["day_pnl"]) if pnl_row else 0.0
            trade_count = int(pnl_row["trade_count"]) if pnl_row else 0

            prev_row = await conn.fetchrow(
                """SELECT COALESCE(SUM(
                    CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                         ELSE -fill_price_paisa * quantity END
                ), 0) / 100.0 AS prev_pnl
                FROM fills WHERE timestamp::date = $1 - INTERVAL '1 day'""",
                today_val,
            )
            prev_pnl = float(prev_row["prev_pnl"]) if prev_row else 0.0

            mtd_row = await conn.fetchrow(
                """SELECT COALESCE(SUM(
                    CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                         ELSE -fill_price_paisa * quantity END
                ), 0) / 100.0 AS mtd_pnl
                FROM fills
                WHERE timestamp >= date_trunc('month', $1::date::timestamp)""",
                today_val,
            )
            mtd_pnl = float(mtd_row["mtd_pnl"]) if mtd_row else 0.0

            strat_rows = await conn.fetch(
                """SELECT
                    COALESCE(s.name, f.strategy_id, 'unknown') AS strategy_name,
                    f.strategy_id,
                    COUNT(DISTINCT f.order_id) AS trades,
                    SUM(CASE WHEN f.side='SELL' THEN f.fill_price_paisa * f.quantity
                             ELSE -f.fill_price_paisa * f.quantity END) / 100.0 AS pnl,
                    COUNT(DISTINCT CASE
                        WHEN f.side='SELL'
                         AND f.fill_price_paisa * f.quantity > 0 THEN f.order_id
                    END) AS wins,
                    COUNT(DISTINCT CASE WHEN f.side='SELL' THEN f.order_id END) AS sell_trades
                FROM fills f
                LEFT JOIN strategies s ON f.strategy_id = s.strategy_id
                WHERE f.timestamp::date = $1
                GROUP BY COALESCE(s.name, f.strategy_id, 'unknown'), f.strategy_id
                ORDER BY pnl DESC""",
                today_val,
            )

            symbol_rows = await conn.fetch(
                """SELECT symbol,
                    SUM(CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                             ELSE -fill_price_paisa * quantity END) / 100.0 AS pnl
                FROM fills WHERE timestamp::date = $1
                GROUP BY symbol ORDER BY pnl DESC""",
                today_val,
            )

            open_pos = await conn.fetch(
                """SELECT symbol, current_qty, avg_entry_price_paisa / 100.0 AS avg_price
                FROM positions WHERE current_qty != 0
                ORDER BY ABS(current_qty) DESC LIMIT 10"""
            )

            order_count = await conn.fetchval(
                "SELECT COUNT(*) FROM orders WHERE created_at::date = $1",
                today_val,
            ) or 0

            active_strategies = await conn.fetchval(
                "SELECT COUNT(*) FROM strategies WHERE is_active = TRUE",
            ) or 0

    finally:
        await pool.close()

    strategies = []
    for row in strat_rows:
        sells = int(row["sell_trades"])
        wins = int(row["wins"])
        strategies.append({
            "name": row["strategy_name"],
            "strategy_id": row["strategy_id"],
            "trades": int(row["trades"]),
            "pnl": round(float(row["pnl"]), 2),
            "win_rate": round(100 * wins / max(sells, 1), 1),
        })

    symbols = [
        {"symbol": r["symbol"], "pnl": round(float(r["pnl"]), 2)}
        for r in symbol_rows
    ]

    positions = [
        {"symbol": r["symbol"], "qty": r["current_qty"],
         "avg_price": round(float(r["avg_price"]), 2)}
        for r in open_pos
    ]

    return {
        "date": today_val.isoformat(),
        "pnl": {
            "today": round(day_pnl, 2),
            "previous_day": round(prev_pnl, 2),
            "change": round(day_pnl - prev_pnl, 2),
            "mtd": round(mtd_pnl, 2),
        },
        "trades": trade_count,
        "orders": order_count,
        "active_strategies": active_strategies,
        "strategies": strategies,
        "top_movers": {
            "best": symbols[0] if symbols else None,
            "worst": symbols[-1] if len(symbols) > 1 else None,
            "all": symbols,
        },
        "positions": positions,
        "positions_count": len(positions),
    }


@app.task(name="worker.send_daily_narrative")
def send_daily_narrative() -> dict:
    """Generate and send a rich daily performance narrative via Telegram."""
    logger.info("Generating daily performance narrative...")
    config = WorkerConfig()

    try:
        narrative = asyncio.run(_build_narrative(config))
    except Exception:
        logger.exception("Failed to build daily narrative")
        return {"status": "failed", "error": "narrative generation failed"}

    send_telegram.delay(narrative)
    logger.info("Daily narrative dispatched to Telegram")
    return {"status": "sent"}

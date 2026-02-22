"""Quick portfolio analysis queries against TimescaleDB.

Usage:
    python scripts/portfolio_query.py summary
    python scripts/portfolio_query.py positions
    python scripts/portfolio_query.py pnl
    python scripts/portfolio_query.py risk
    python scripts/portfolio_query.py compliance
"""
from __future__ import annotations

import asyncio
import json
import sys

import asyncpg

DB_URL = "postgresql://chetak:change-me-local@localhost:5432/trading_db"


async def _query(query_type: str) -> None:
    pool = await asyncpg.create_pool(DB_URL, min_size=1, max_size=2)
    try:
        async with pool.acquire() as conn:
            if query_type == "summary":
                await _summary(conn)
            elif query_type == "positions":
                await _positions(conn)
            elif query_type == "pnl":
                await _pnl(conn)
            elif query_type == "risk":
                await _risk(conn)
            elif query_type == "compliance":
                await _compliance(conn)
            else:
                print(f"Unknown query type: {query_type}")
                print("Valid types: summary, positions, pnl, risk, compliance")
    finally:
        await pool.close()


async def _summary(conn: asyncpg.Connection) -> None:
    print("=== PORTFOLIO SUMMARY ===\n")

    pos_count = await conn.fetchval("SELECT COUNT(*) FROM positions WHERE current_qty != 0")
    strat_count = await conn.fetchval("SELECT COUNT(*) FROM strategies WHERE is_active = TRUE")

    pnl_row = await conn.fetchrow(
        """SELECT COALESCE(SUM(
            CASE WHEN side='SELL' THEN fill_price_paisa * quantity
                 ELSE -fill_price_paisa * quantity END
        ), 0) / 100.0 AS day_pnl,
        COUNT(DISTINCT order_id) AS trade_count
        FROM fills WHERE timestamp::date = CURRENT_DATE"""
    )

    print(f"Open positions: {pos_count}")
    print(f"Active strategies: {strat_count}")
    print(f"Day P&L: Rs.{float(pnl_row['day_pnl']):,.2f}")
    print(f"Trades today: {pnl_row['trade_count']}")


async def _positions(conn: asyncpg.Connection) -> None:
    print("=== OPEN POSITIONS ===\n")

    rows = await conn.fetch(
        """SELECT symbol, strategy_id, current_qty, side,
            avg_entry_price_paisa / 100.0 AS avg_price,
            realized_pnl, unrealized_pnl
        FROM positions WHERE current_qty != 0
        ORDER BY ABS(unrealized_pnl) DESC"""
    )

    if not rows:
        print("No open positions.")
        return

    print(f"{'Symbol':<15} {'Strategy':<15} {'Qty':>8} {'Entry':>10} {'Unreal P&L':>12}")
    print("-" * 65)
    for r in rows:
        print(
            f"{r['symbol']:<15} {(r['strategy_id'] or '-'):<15} "
            f"{r['current_qty']:>8} {float(r['avg_price']):>10,.2f} "
            f"Rs.{float(r['unrealized_pnl']):>10,.2f}"
        )


async def _pnl(conn: asyncpg.Connection) -> None:
    print("=== P&L BY STRATEGY ===\n")

    rows = await conn.fetch(
        """SELECT
            COALESCE(s.name, f.strategy_id, 'unknown') AS strategy_name,
            COUNT(DISTINCT f.order_id) AS trades,
            SUM(CASE WHEN f.side='SELL' THEN f.fill_price_paisa * f.quantity
                     ELSE -f.fill_price_paisa * f.quantity END) / 100.0 AS pnl
        FROM fills f
        LEFT JOIN strategies s ON f.strategy_id = s.strategy_id
        WHERE f.timestamp::date = CURRENT_DATE
        GROUP BY COALESCE(s.name, f.strategy_id, 'unknown')
        ORDER BY pnl DESC"""
    )

    if not rows:
        print("No trades today.")
        return

    print(f"{'Strategy':<25} {'Trades':>8} {'P&L':>15}")
    print("-" * 50)
    for r in rows:
        print(f"{r['strategy_name']:<25} {r['trades']:>8} Rs.{float(r['pnl']):>12,.2f}")


async def _risk(conn: asyncpg.Connection) -> None:
    print("=== RISK METRICS ===\n")

    margin = await conn.fetchrow(
        """SELECT utilization_pct, total_used, total_available
        FROM margin_snapshots
        WHERE timestamp::date = CURRENT_DATE
        ORDER BY timestamp DESC LIMIT 1"""
    )

    if margin:
        print(f"Margin used: {float(margin['utilization_pct']):.1f}%")
        print(f"  Available: Rs.{float(margin['total_available']):,.2f}")
        print(f"  Used:      Rs.{float(margin['total_used']):,.2f}")
    else:
        print("No margin snapshot today.")

    breaches = await conn.fetchval(
        """SELECT COUNT(*) FROM audit_log
        WHERE action LIKE 'risk%%' AND created_at::date = CURRENT_DATE"""
    )
    print(f"\nRisk breaches today: {breaches or 0}")


async def _compliance(conn: asyncpg.Connection) -> None:
    print("=== COMPLIANCE STATUS ===\n")

    rows = await conn.fetch(
        """SELECT
            COALESCE(o.algo_id, 'UNTAGGED') AS algo_id,
            COUNT(o.order_id) AS orders,
            COUNT(DISTINCT f.order_id) AS trades
        FROM orders o
        LEFT JOIN fills f ON o.order_id = f.order_id
        WHERE o.created_at::date = CURRENT_DATE
        GROUP BY COALESCE(o.algo_id, 'UNTAGGED')"""
    )

    if not rows:
        print("No orders today.")
        return

    print(f"{'Algo ID':<20} {'Orders':>8} {'Trades':>8} {'OTR':>8} {'Status':>10}")
    print("-" * 58)
    for r in rows:
        orders = int(r["orders"])
        trades = int(r["trades"])
        otr = round(orders / max(trades, 1), 1)
        status = "BREACH" if otr > 50 else "OK"
        print(f"{r['algo_id']:<20} {orders:>8} {trades:>8} {otr:>8.1f} {status:>10}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/portfolio_query.py <query_type>")
        print("Types: summary, positions, pnl, risk, compliance")
        sys.exit(1)

    asyncio.run(_query(sys.argv[1]))

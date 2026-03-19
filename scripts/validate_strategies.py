#!/usr/bin/env python3
"""Validate active strategies by running backtests on recent daily data.

Standalone script — reads active strategies from DB, runs BacktestEngine
for each, prints a summary table with Sharpe, Sortino, MaxDD, WinRate,
and flags strategies that need review.

Usage:
    python scripts/validate_strategies.py --db-url postgresql://chetak:pw@localhost:5432/trading_db
    python scripts/validate_strategies.py --days 90 --capital 10000

Requires: asyncpg, packages/chetak-strategies, services/simulation
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

# Add packages + services to sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
for pkg_path in [
    REPO_ROOT / "services" / "simulation" / "src",
    REPO_ROOT / "packages" / "chetak-strategies" / "src",
    REPO_ROOT / "packages" / "chetak-models" / "src",
    REPO_ROOT / "packages" / "chetak-config-common" / "src",
]:
    sys.path.insert(0, str(pkg_path))


async def get_active_strategies(db_url: str) -> list[dict]:
    """Query active strategies from DB."""
    import asyncpg

    conn = await asyncpg.connect(db_url)
    try:
        rows = await conn.fetch(
            "SELECT strategy_id, strategy_type, name, parameters FROM strategies WHERE is_active = TRUE",
        )
        result = []
        for r in rows:
            params = json.loads(r["parameters"]) if isinstance(r["parameters"], str) else r["parameters"]
            result.append({
                "strategy_id": r["strategy_id"],
                "strategy_type": r["strategy_type"],
                "name": r["name"],
                "parameters": params,
            })
        return result
    finally:
        await conn.close()


async def run_backtest(db_url: str, strategy: dict, days: int, capital: float) -> dict:
    """Run backtest for a single strategy. Returns summary dict."""
    from backtesting.engine import BacktestConfig, BacktestEngine

    params = strategy["parameters"].copy()
    symbols = params.pop("symbols", [])
    params.pop("risk_budget", None)
    params.pop("max_position_size", None)

    if not symbols:
        return {
            "strategy_id": strategy["strategy_id"],
            "name": strategy["name"],
            "sharpe": 0.0,
            "sortino": 0.0,
            "max_dd": 0.0,
            "win_rate": 0.0,
            "trades": 0,
            "verdict": "SKIP (no symbols)",
        }

    end = date.today()
    start = end - timedelta(days=days)

    config = BacktestConfig(
        strategy_name=strategy["strategy_type"],
        strategy_params=params,
        symbols=symbols,
        start_date=start.isoformat(),
        end_date=end.isoformat(),
        initial_capital=capital,
        slippage_bps=5.0,
    )

    try:
        engine = BacktestEngine(dsn=db_url)
        result = await engine.run(config)

        sharpe = result.sharpe_ratio
        sortino = result.sortino_ratio
        max_dd = result.max_drawdown * 100  # percent
        win_rate = result.win_rate * 100

        # Verdict logic
        if result.total_trades == 0:
            verdict = "NO TRADES"
        elif sharpe < 0:
            verdict = "REVIEW (Sharpe < 0)"
        elif max_dd > 15:
            verdict = "REVIEW (DD > 15%)"
        elif sharpe > 1.0:
            verdict = "STRONG"
        else:
            verdict = "OK"

        return {
            "strategy_id": strategy["strategy_id"],
            "name": strategy["name"],
            "sharpe": round(sharpe, 2),
            "sortino": round(sortino, 2),
            "max_dd": round(max_dd, 1),
            "win_rate": round(win_rate, 1),
            "trades": result.total_trades,
            "verdict": verdict,
        }
    except Exception as e:
        return {
            "strategy_id": strategy["strategy_id"],
            "name": strategy["name"],
            "sharpe": 0.0,
            "sortino": 0.0,
            "max_dd": 0.0,
            "win_rate": 0.0,
            "trades": 0,
            "verdict": f"ERROR: {e!s:.50}",
        }


async def main_async(db_url: str, days: int, capital: float) -> int:
    strategies = await get_active_strategies(db_url)
    print(f"Found {len(strategies)} active strategies. Running {days}-day backtests with Rs {capital:,.0f} capital...\n")

    results = []
    for i, strat in enumerate(strategies, 1):
        print(f"  [{i}/{len(strategies)}] {strat['name']} ({strat['strategy_type']})...", end=" ", flush=True)
        r = await run_backtest(db_url, strat, days, capital)
        results.append(r)
        print(r["verdict"])

    # Print summary table
    print(f"\n{'='*90}")
    print(f"{'Strategy':<25} {'Sharpe':>7} {'Sortino':>8} {'MaxDD%':>7} {'WinRate%':>9} {'Trades':>7} {'Verdict':<20}")
    print(f"{'-'*25} {'-'*7} {'-'*8} {'-'*7} {'-'*9} {'-'*7} {'-'*20}")
    for r in results:
        print(
            f"{r['name']:<25} {r['sharpe']:>7.2f} {r['sortino']:>8.2f} "
            f"{r['max_dd']:>7.1f} {r['win_rate']:>9.1f} {r['trades']:>7} {r['verdict']:<20}"
        )
    print(f"{'='*90}")

    review_count = sum(1 for r in results if "REVIEW" in r["verdict"] or "ERROR" in r["verdict"])
    if review_count:
        print(f"\n{review_count} strategies need review.")
    else:
        print("\nAll strategies within acceptable parameters.")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate strategies via backtest")
    parser.add_argument("--db-url", default=os.getenv("DATABASE_URL", "postgresql://chetak:change-me-local@localhost:5432/trading_db"))
    parser.add_argument("--days", type=int, default=90, help="Backtest lookback days (default: 90)")
    parser.add_argument("--capital", type=float, default=10000.0, help="Initial capital in Rs (default: 10000)")
    args = parser.parse_args()

    return asyncio.run(main_async(args.db_url, args.days, args.capital))


if __name__ == "__main__":
    sys.exit(main())

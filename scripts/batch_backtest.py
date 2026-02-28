#!/usr/bin/env python3
"""Batch backtester — run multiple strategies across Nifty 50 symbols.

Reads nifty50_symbols.csv, iterates over STRATEGY_REGISTRY, runs BacktestEngine
for each strategy × symbol-set combination, and writes a summary CSV + JSON report.

Usage:
    python scripts/batch_backtest.py --start 2023-01-01
    python scripts/batch_backtest.py --strategies "ema_crossover,bollinger_breakout" --symbols "RELIANCE,TCS"
    python scripts/batch_backtest.py --start 2023-01-01 --capital 500000 --output reports/backtests

Requires:
    - TimescaleDB running with historical data loaded
    - psycopg2-binary, chetak-strategies, chetak-models, simulation service on path
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — add packages and simulation service to sys.path
# ---------------------------------------------------------------------------
_ROOT = Path(__file__).resolve().parent.parent
_PACKAGE_DIRS = [
    _ROOT / "packages" / "chetak-strategies" / "src",
    _ROOT / "packages" / "chetak-models" / "src",
    _ROOT / "packages" / "chetak-config-common" / "src",
    _ROOT / "packages" / "chetak-analytics-common" / "src",
    _ROOT / "packages" / "chetak-risk-common" / "src",
    _ROOT / "packages" / "chetak-broker-common" / "src",
    _ROOT / "packages" / "chetak-features" / "src",
    _ROOT / "packages" / "chetak-infra-common" / "src",
    _ROOT / "packages" / "chetak-events" / "src",
    _ROOT / "services" / "simulation" / "src",
]
for p in _PACKAGE_DIRS:
    ps = str(p)
    if ps not in sys.path:
        sys.path.insert(0, ps)


def _load_symbols(csv_path: Path, filter_names: list[str] | None = None) -> list[str]:
    """Load NSE equity symbols from the CSV, optionally filtering by short name."""
    symbols: list[str] = []
    with open(csv_path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            sym = row["symbol"].strip()
            if filter_names:
                # Match by short name (e.g. "RELIANCE" matches "NSE:RELIANCE-EQ")
                short = sym.replace("NSE:", "").replace("-EQ", "")
                if short not in filter_names:
                    continue
            symbols.append(sym)
    return symbols


def _build_dsn(args: argparse.Namespace) -> str:
    """Build PostgreSQL DSN from CLI args."""
    return (
        f"postgresql://{args.user}:{args.password}"
        f"@{args.host}:{args.port}/{args.db}"
    )


async def _run_backtest(dsn: str, strategy_name: str, symbols: list[str],
                        start: str, end: str, capital: float) -> dict:
    """Run a single backtest and return a result dict."""
    from backtesting.engine import BacktestConfig, BacktestEngine

    engine = BacktestEngine(dsn=dsn)
    config = BacktestConfig(
        strategy_name=strategy_name,
        strategy_params={},
        symbols=symbols,
        start_date=start,
        end_date=end,
        initial_capital=capital,
        slippage_bps=5.0,
        use_indian_cost_model=True,
        max_position_size=500,
    )

    try:
        result = await engine.run(config)
        return {
            "strategy": strategy_name,
            "symbols": len(symbols),
            "total_pnl": round(result.total_pnl, 2),
            "total_trades": result.total_trades,
            "win_rate": round(result.win_rate, 2),
            "sharpe_ratio": round(result.sharpe_ratio, 3),
            "sortino_ratio": round(result.sortino_ratio, 3),
            "calmar_ratio": round(result.calmar_ratio, 3),
            "max_drawdown": round(result.max_drawdown, 2),
            "profit_factor": round(result.profit_factor, 3),
            "total_commission": round(result.total_commission, 2),
            "elapsed_ms": round(result.elapsed_ms, 1),
            "error": None,
        }
    except Exception as e:
        return {
            "strategy": strategy_name,
            "symbols": len(symbols),
            "total_pnl": 0.0,
            "total_trades": 0,
            "win_rate": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "calmar_ratio": 0.0,
            "max_drawdown": 0.0,
            "profit_factor": 0.0,
            "total_commission": 0.0,
            "elapsed_ms": 0.0,
            "error": str(e),
        }


def _print_summary(results: list[dict]) -> None:
    """Print a console table sorted by Sharpe ratio."""
    # Sort by Sharpe descending (errors at bottom)
    ranked = sorted(results, key=lambda r: r["sharpe_ratio"], reverse=True)

    header = (
        f"{'Strategy':<28s} {'PnL':>12s} {'Sharpe':>8s} "
        f"{'MaxDD':>8s} {'Win%':>7s} {'Trades':>8s} {'Time':>8s}"
    )
    sep = "=" * len(header)

    print(f"\n{sep}")
    print(header)
    print("-" * len(header))

    for r in ranked:
        if r["error"]:
            print(f"{r['strategy']:<28s}  ** ERROR: {r['error'][:50]}")
            continue

        pnl_str = f"{r['total_pnl']:+,.0f}"
        dd_str = f"-{r['max_drawdown']:.2f}%"
        time_str = f"{r['elapsed_ms'] / 1000:.1f}s"
        print(
            f"{r['strategy']:<28s} {pnl_str:>12s} {r['sharpe_ratio']:>8.3f} "
            f"{dd_str:>8s} {r['win_rate']:>6.1f}% {r['total_trades']:>8d} "
            f"{time_str:>8s}"
        )

    print(sep)
    total_elapsed = sum(r["elapsed_ms"] for r in results) / 1000
    print(f"  {len(results)} strategies tested in {total_elapsed:.1f}s total\n")


def _save_reports(results: list[dict], output_dir: Path) -> tuple[Path, Path]:
    """Save results as CSV + JSON."""
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    csv_path = output_dir / f"backtest_{ts}.csv"
    json_path = output_dir / f"backtest_{ts}.json"

    # CSV
    if results:
        fieldnames = list(results[0].keys())
        with open(csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(results)

    # JSON
    report = {
        "generated_at": datetime.now().isoformat(),
        "total_strategies": len(results),
        "results": results,
    }
    with open(json_path, "w") as f:
        json.dump(report, f, indent=2)

    return csv_path, json_path


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Batch backtest runner for Nifty 50 strategies",
    )
    parser.add_argument(
        "--strategies", default="all",
        help='Comma-separated strategy names, or "all" (default: all)',
    )
    parser.add_argument(
        "--symbols", default="",
        help="Comma-separated short symbol names to filter (e.g. RELIANCE,TCS)",
    )
    parser.add_argument("--start", default="2023-01-01", help="Start date (ISO)")
    parser.add_argument("--end", default="", help="End date (ISO, default: today)")
    parser.add_argument(
        "--capital", type=float, default=1_000_000.0,
        help="Initial capital in INR (default: 10,00,000)",
    )
    parser.add_argument(
        "--output", default="reports/backtests",
        help="Output directory for CSV/JSON reports",
    )
    # DB connection
    parser.add_argument("--host", default=os.getenv("POSTGRES_HOST", "localhost"))
    parser.add_argument(
        "--port", type=int,
        default=int(os.getenv("POSTGRES_PORT", "5432")),
    )
    parser.add_argument("--db", default=os.getenv("POSTGRES_DB", "trading_db"))
    parser.add_argument("--user", default=os.getenv("POSTGRES_USER", "chetak"))
    parser.add_argument(
        "--password",
        default=os.getenv("POSTGRES_PASSWORD", "change-me-local"),
    )
    args = parser.parse_args()

    # --- Resolve symbols ---
    csv_path = _ROOT / "scripts" / "data" / "nifty50_symbols.csv"
    filter_names = (
        [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
        if args.symbols
        else None
    )
    symbols = _load_symbols(csv_path, filter_names)
    if not symbols:
        print("ERROR: No symbols found. Check --symbols filter or CSV file.")
        sys.exit(1)

    # --- Resolve strategies ---
    # Import triggers @register_strategy decorators
    import chetak_strategies.builtin  # noqa: F401
    from chetak_strategies import STRATEGY_REGISTRY

    if args.strategies == "all":
        strategy_names = sorted(STRATEGY_REGISTRY.keys())
    else:
        strategy_names = [s.strip() for s in args.strategies.split(",") if s.strip()]
        # Validate
        for name in strategy_names:
            if name not in STRATEGY_REGISTRY:
                print(f"ERROR: Unknown strategy '{name}'. "
                      f"Available: {sorted(STRATEGY_REGISTRY.keys())}")
                sys.exit(1)

    # Exclude ml_signal (requires model server)
    strategy_names = [s for s in strategy_names if s != "ml_signal"]

    dsn = _build_dsn(args)
    end_date = args.end or datetime.now().strftime("%Y-%m-%d")

    print("Batch Backtest Runner")
    print(f"  Strategies: {len(strategy_names)} ({', '.join(strategy_names)})")
    print(f"  Symbols:    {len(symbols)}")
    print(f"  Period:     {args.start} to {end_date}")
    print(f"  Capital:    {args.capital:,.0f}")
    print(f"  DSN:        {args.host}:{args.port}/{args.db}")
    print()

    # --- Run backtests sequentially ---
    results: list[dict] = []
    for i, strat_name in enumerate(strategy_names, 1):
        print(f"  [{i}/{len(strategy_names)}] Running {strat_name}...", end=" ",
              flush=True)
        result = await _run_backtest(
            dsn, strat_name, symbols, args.start, end_date, args.capital,
        )
        if result["error"]:
            print(f"ERROR: {result['error'][:60]}")
        else:
            print(
                f"PnL={result['total_pnl']:+,.0f}  "
                f"Sharpe={result['sharpe_ratio']:.3f}  "
                f"Trades={result['total_trades']}  "
                f"({result['elapsed_ms'] / 1000:.1f}s)"
            )
        results.append(result)

    # --- Summary ---
    _print_summary(results)

    # --- Save reports ---
    output_dir = Path(args.output)
    csv_out, json_out = _save_reports(results, output_dir)
    print("  Reports saved:")
    print(f"    CSV:  {csv_out}")
    print(f"    JSON: {json_out}")


if __name__ == "__main__":
    asyncio.run(main())

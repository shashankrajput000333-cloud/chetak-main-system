#!/usr/bin/env python3
"""Download real OHLCV daily data from Yahoo Finance for Nifty 200 symbols.

Standalone script (no Celery/Redis dependency). Queries DB for existing data
and only downloads missing date ranges. Stores in ``market_data.ohlcv_daily``.

Usage:
    python scripts/seed_real_ohlcv.py --days 730 --password <db_pw>
    python scripts/seed_real_ohlcv.py --days 365 --host localhost --port 5432

Requires: psycopg2-binary, yfinance  (pip install psycopg2-binary yfinance)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import date, timedelta, timezone
from pathlib import Path

try:
    import psycopg2
    from psycopg2.extras import execute_values
except ImportError:
    print("ERROR: psycopg2-binary is required.  pip install psycopg2-binary")
    sys.exit(1)

# Add worker src to path for yahoo_fetcher
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(REPO_ROOT / "services" / "worker" / "src"))

from data.yahoo_fetcher import fetch_daily_ohlcv  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


def load_symbols(symbols_file: Path) -> list[str]:
    """Load canonical symbols from nifty200_symbols.json."""
    with open(symbols_file) as f:
        data = json.load(f)

    symbols: list[str] = []
    for item in data.get("indices", []) + data.get("equities", []):
        symbols.append(item["symbol"])
    return symbols


def get_latest_dates(
    conn, symbols: list[str],
) -> dict[str, date]:
    """Query DB for latest ohlcv_daily date per symbol."""
    cur = conn.cursor()
    cur.execute("""
        SELECT symbol, MAX(ts)::date
        FROM market_data.ohlcv_daily
        GROUP BY symbol
    """)
    result: dict[str, date] = {}
    for row in cur.fetchall():
        result[row[0]] = row[1]
    cur.close()
    return result


def store_candles(conn, symbol: str, candles: list[dict]) -> int:
    """Upsert daily candles into market_data.ohlcv_daily."""
    if not candles:
        return 0

    rows = []
    for c in candles:
        rows.append((
            c["ts"],
            symbol,
            c["open"],
            c["high"],
            c["low"],
            c["close"],
            c["volume"],
        ))

    cur = conn.cursor()
    execute_values(
        cur,
        """
        INSERT INTO market_data.ohlcv_daily (ts, symbol, o, h, l, c, v)
        VALUES %s
        ON CONFLICT (ts, symbol) DO UPDATE SET
            o = EXCLUDED.o,
            h = EXCLUDED.h,
            l = EXCLUDED.l,
            c = EXCLUDED.c,
            v = EXCLUDED.v
        """,
        rows,
        page_size=5000,
    )
    conn.commit()
    cur.close()
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download real OHLCV data from Yahoo Finance for Nifty 200",
    )
    parser.add_argument(
        "--days", type=int, default=730,
        help="Days of history to download (default: 730 = ~2 years)",
    )
    parser.add_argument(
        "--batch-size", type=int, default=5,
        help="Symbols per Yahoo Finance batch (default: 5)",
    )
    parser.add_argument(
        "--host",
        default=os.getenv("POSTGRES_HOST", "localhost"),
    )
    parser.add_argument(
        "--port", type=int,
        default=int(os.getenv("POSTGRES_PORT", "5432")),
    )
    parser.add_argument(
        "--db",
        default=os.getenv("POSTGRES_DB", "trading_db"),
    )
    parser.add_argument(
        "--user",
        default=os.getenv("POSTGRES_USER", "chetak"),
    )
    parser.add_argument(
        "--password",
        default=os.getenv("POSTGRES_PASSWORD", "change-me-local"),
    )
    args = parser.parse_args()

    # Load symbols
    symbols_file = SCRIPT_DIR / "nifty200_symbols.json"
    if not symbols_file.exists():
        print(f"ERROR: Missing {symbols_file}")
        return 1

    symbols = load_symbols(symbols_file)
    print(f"Loaded {len(symbols)} symbols from {symbols_file.name}")

    # Connect to DB
    print(f"Connecting to {args.host}:{args.port}/{args.db} as {args.user}...")
    conn = psycopg2.connect(
        host=args.host,
        port=args.port,
        dbname=args.db,
        user=args.user,
        password=args.password,
    )
    print("Connected.")

    # Check existing data
    latest_dates = get_latest_dates(conn, symbols)
    today = date.today()
    start_default = today - timedelta(days=args.days)

    # Process in batches
    total_symbols = len(symbols)
    success_count = 0
    fail_count = 0
    skip_count = 0
    total_candles = 0
    start_time = time.time()

    # Process symbols in batches for Yahoo Finance
    for batch_start in range(0, total_symbols, args.batch_size):
        batch_symbols = symbols[batch_start:batch_start + args.batch_size]

        # Determine date ranges per symbol
        symbols_to_fetch: list[str] = []
        start_dates: dict[str, date] = {}

        for sym in batch_symbols:
            if sym in latest_dates:
                last_date = latest_dates[sym]
                if last_date >= today - timedelta(days=2):
                    # Already up-to-date (within 2 days to account for weekends)
                    idx = symbols.index(sym) + 1
                    print(f"  [{idx}/{total_symbols}] {sym} — already up-to-date (last: {last_date})")
                    skip_count += 1
                    continue
                # Fetch from day after last date
                start_dates[sym] = last_date + timedelta(days=1)
            else:
                start_dates[sym] = start_default

            symbols_to_fetch.append(sym)

        if not symbols_to_fetch:
            continue

        # Use the earliest start date for the batch
        batch_start_date = min(start_dates[s] for s in symbols_to_fetch)

        try:
            results = fetch_daily_ohlcv(
                symbols=symbols_to_fetch,
                start_date=batch_start_date,
                end_date=today,
                batch_size=len(symbols_to_fetch),  # Already batched
            )

            for sym in symbols_to_fetch:
                idx = symbols.index(sym) + 1
                if sym in results and results[sym]:
                    candles = results[sym]
                    # Filter candles to only include dates after the symbol's last date
                    sym_start = start_dates[sym]
                    filtered = [
                        c for c in candles
                        if c["ts"].date() >= sym_start
                    ]
                    stored = store_candles(conn, sym, filtered)
                    total_candles += stored

                    first_date = filtered[0]["ts"].date() if filtered else "N/A"
                    last_date = filtered[-1]["ts"].date() if filtered else "N/A"
                    print(f"  [{idx}/{total_symbols}] {sym} — {stored} candles stored ({first_date} to {last_date})")
                    success_count += 1
                else:
                    print(f"  [{idx}/{total_symbols}] {sym} — no data returned")
                    fail_count += 1

        except Exception as e:
            for sym in symbols_to_fetch:
                idx = symbols.index(sym) + 1
                print(f"  [{idx}/{total_symbols}] {sym} — FAILED: {e}")
                fail_count += 1

    elapsed = time.time() - start_time
    conn.close()

    # Summary
    print(f"\n{'=' * 60}")
    print(f"  Total symbols:    {total_symbols}")
    print(f"  Downloaded:       {success_count}")
    print(f"  Skipped (fresh):  {skip_count}")
    print(f"  Failed:           {fail_count}")
    print(f"  Total candles:    {total_candles:,}")
    print(f"  Elapsed:          {elapsed:.1f}s")
    print(f"{'=' * 60}")

    # Exit code: 1 if >10% failed
    threshold = total_symbols * 0.10
    if fail_count > threshold:
        print(f"\nWARNING: {fail_count} failures exceeds 10% threshold ({threshold:.0f})")
        return 1

    print("\nReal OHLCV data seeding complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Download daily OHLCV data from yfinance for Nifty 50 symbols into TimescaleDB.

Reads symbols from scripts/data/nifty50_symbols.csv, downloads daily candles
via yfinance, and upserts into market_data.ohlcv_daily.

Usage:
    python scripts/download_daily_data.py --years 3
    python scripts/download_daily_data.py --symbols "RELIANCE,TCS" --years 1
    python scripts/download_daily_data.py --symbols all --years 5

Requires: yfinance, psycopg2-binary
    pip install yfinance psycopg2-binary
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import yfinance as yf
except ImportError:
    print("ERROR: yfinance is required.  pip install yfinance")
    sys.exit(1)

try:
    import psycopg2
    from psycopg2.extras import execute_values
except ImportError:
    print("ERROR: psycopg2-binary is required.  pip install psycopg2-binary")
    sys.exit(1)

IST = timezone(timedelta(hours=5, minutes=30))

# Resolve CSV path relative to this script
SCRIPT_DIR = Path(__file__).resolve().parent
CSV_PATH = SCRIPT_DIR / "data" / "nifty50_symbols.csv"


def load_symbols(csv_path: Path, filter_symbols: list[str] | None = None) -> list[dict]:
    """Load symbols from CSV, optionally filtering by NSE short name."""
    symbols = []
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Extract short name: NSE:RELIANCE-EQ -> RELIANCE
            short_name = row["symbol"].split(":")[1].replace("-EQ", "")
            if filter_symbols and short_name not in filter_symbols:
                continue
            symbols.append({
                "symbol": row["symbol"],           # NSE:RELIANCE-EQ
                "ticker": row["yfinance_ticker"],   # RELIANCE.NS
                "short_name": short_name,
            })
    return symbols


def download_and_store(
    conn,
    symbols: list[dict],
    years: int,
    sleep_between: float = 0.5,
) -> tuple[int, list[str]]:
    """Download daily data from yfinance and upsert into ohlcv_daily.

    Returns (total_rows_stored, list_of_failed_symbols).
    """
    cur = conn.cursor()
    cur.execute("SET search_path TO market_data, public;")
    conn.commit()

    end_date = datetime.now(IST).strftime("%Y-%m-%d")
    start_date = (datetime.now(IST) - timedelta(days=years * 365)).strftime("%Y-%m-%d")

    total_rows = 0
    failures: list[str] = []

    for i, sym in enumerate(symbols, 1):
        ticker = sym["ticker"]
        db_symbol = sym["symbol"]
        short = sym["short_name"]

        print(f"  [{i}/{len(symbols)}] {short} ({ticker}) ...", end=" ", flush=True)

        try:
            t = yf.Ticker(ticker)
            df = t.history(start=start_date, end=end_date, interval="1d")

            if df.empty:
                print("no data")
                failures.append(short)
                continue

            rows = []
            for ts, row in df.iterrows():
                # yfinance returns tz-aware DatetimeIndex
                ts_dt = ts.to_pydatetime()
                if ts_dt.tzinfo is None:
                    ts_dt = ts_dt.replace(tzinfo=IST)

                o = round(float(row["Open"]), 2)
                h = round(float(row["High"]), 2)
                l = round(float(row["Low"]), 2)  # noqa: E741
                c = round(float(row["Close"]), 2)
                v = int(row["Volume"])

                # Skip rows with zero/NaN prices
                if o <= 0 or h <= 0 or l <= 0 or c <= 0:
                    continue

                rows.append((ts_dt, db_symbol, o, h, l, c, v))

            if not rows:
                print("no valid rows")
                failures.append(short)
                continue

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
            total_rows += len(rows)
            print(f"{len(rows)} rows ({df.index[0].date()} to {df.index[-1].date()})")

        except Exception as e:
            print(f"FAILED: {e}")
            failures.append(short)
            conn.rollback()

        # Rate limit courtesy
        if i < len(symbols):
            time.sleep(sleep_between)

    cur.close()
    return total_rows, failures


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download daily OHLCV data from yfinance for Nifty 50",
    )
    parser.add_argument(
        "--years", type=int, default=3,
        help="Years of history to download (default: 3)",
    )
    parser.add_argument(
        "--symbols", type=str, default="all",
        help='Comma-separated symbols (short names) or "all" (default: all)',
    )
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

    # Load symbols
    filter_list = None
    if args.symbols != "all":
        filter_list = [s.strip().upper() for s in args.symbols.split(",")]

    symbols = load_symbols(CSV_PATH, filter_list)
    if not symbols:
        print(f"ERROR: No symbols found. Check {CSV_PATH}")
        sys.exit(1)

    print(f"Connecting to {args.host}:{args.port}/{args.db} as {args.user}...")
    conn = psycopg2.connect(
        host=args.host, port=args.port,
        dbname=args.db, user=args.user, password=args.password,
    )
    print(
        f"Connected. Downloading {args.years} years of daily data "
        f"for {len(symbols)} symbols...\n",
    )

    try:
        total, failures = download_and_store(conn, symbols, args.years)
    finally:
        conn.close()

    # Summary
    print(f"\n{'=' * 60}")
    print(f"  Total rows stored: {total:,}")
    print(f"  Symbols succeeded: {len(symbols) - len(failures)}/{len(symbols)}")
    if failures:
        print(f"  Failed: {', '.join(failures)}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()

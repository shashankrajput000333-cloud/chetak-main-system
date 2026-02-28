#!/usr/bin/env python3
"""Aggregate OHLCV data from 1-minute candles into higher timeframes.

Populates market_data.ohlcv_5m, ohlcv_15m, ohlcv_1h from ohlcv_1m data.
Also re-aggregates ohlcv_daily from ohlcv_1m for completeness.

Usage:
    python scripts/aggregate_timeframes.py
    python scripts/aggregate_timeframes.py --symbol "NSE:RELIANCE-EQ"

Requires: psycopg2-binary
"""
from __future__ import annotations

import argparse
import os
import sys
import time

try:
    import psycopg2
except ImportError:
    print("ERROR: psycopg2-binary is required.  pip install psycopg2-binary")
    sys.exit(1)


# Target tables and their time_bucket intervals
AGGREGATION_TARGETS = [
    ("ohlcv_5m", "5 minutes"),
    ("ohlcv_15m", "15 minutes"),
    ("ohlcv_1h", "1 hour"),
    ("ohlcv_daily", "1 day"),
]


def aggregate(conn, symbol_filter: str | None = None) -> dict[str, int]:
    """Run aggregation for all target timeframes.

    Returns dict of table_name -> rows_upserted.
    """
    cur = conn.cursor()
    cur.execute("SET search_path TO market_data, public;")
    conn.commit()

    results: dict[str, int] = {}

    for table, interval in AGGREGATION_TARGETS:
        print(f"  Aggregating {table} ({interval}) ...", end=" ", flush=True)
        start = time.time()

        where_clause = ""
        if symbol_filter:
            where_clause = f"WHERE symbol = '{symbol_filter}'"

        # Use first() for open (first value in bucket), last() for close,
        # but TimescaleDB first/last need an ordering column.
        # Fallback: (array_agg ORDER BY) pattern works everywhere.
        sql = f"""
            INSERT INTO market_data.{table} (ts, symbol, o, h, l, c, v)
            SELECT
                time_bucket('{interval}', ts) AS bucket,
                symbol,
                (array_agg(o ORDER BY ts ASC))[1] AS o,
                max(h) AS h,
                min(l) AS l,
                (array_agg(c ORDER BY ts DESC))[1] AS c,
                sum(v) AS v
            FROM market_data.ohlcv_1m
            {where_clause}
            GROUP BY bucket, symbol
            HAVING count(*) > 0
            ON CONFLICT (ts, symbol) DO UPDATE SET
                o = EXCLUDED.o,
                h = EXCLUDED.h,
                l = EXCLUDED.l,
                c = EXCLUDED.c,
                v = EXCLUDED.v
        """

        try:
            cur.execute(sql)
            rows = cur.rowcount
            conn.commit()
            elapsed = time.time() - start
            print(f"{rows:,} rows ({elapsed:.1f}s)")
            results[table] = rows
        except Exception as e:
            print(f"FAILED: {e}")
            conn.rollback()
            results[table] = 0

    cur.close()
    return results


def print_summary(conn) -> None:
    """Print row counts per table for verification."""
    cur = conn.cursor()
    print("\n  Table row counts:")
    for table, _ in [("ohlcv_1m", "")] + AGGREGATION_TARGETS:
        cur.execute(f"SELECT count(*) FROM market_data.{table}")
        count = cur.fetchone()[0]
        print(f"    {table:20s} {count:>12,} rows")

    # Symbol breakdown for ohlcv_daily
    cur.execute("""
        SELECT symbol, count(*), min(ts)::date, max(ts)::date
        FROM market_data.ohlcv_daily
        GROUP BY symbol ORDER BY symbol
    """)
    rows = cur.fetchall()
    if rows:
        print(f"\n  Daily data coverage ({len(rows)} symbols):")
        for sym, cnt, min_ts, max_ts in rows[:10]:
            print(f"    {sym:25s} {cnt:>6,} days  ({min_ts} to {max_ts})")
        if len(rows) > 10:
            print(f"    ... and {len(rows) - 10} more symbols")
    cur.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Aggregate 1-minute OHLCV into higher timeframes",
    )
    parser.add_argument(
        "--symbol", type=str, default=None,
        help="Filter to single symbol (e.g. NSE:RELIANCE-EQ)",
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

    print(f"Connecting to {args.host}:{args.port}/{args.db} as {args.user}...")
    conn = psycopg2.connect(
        host=args.host, port=args.port,
        dbname=args.db, user=args.user, password=args.password,
    )

    filter_msg = f" for {args.symbol}" if args.symbol else " for all symbols"
    print(f"Connected. Aggregating timeframes{filter_msg}...\n")

    try:
        results = aggregate(conn, args.symbol)
        print_summary(conn)
    finally:
        conn.close()

    total = sum(results.values())
    print(f"\n{'=' * 60}")
    print(f"  Total rows upserted: {total:,}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()

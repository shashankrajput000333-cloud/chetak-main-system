#!/usr/bin/env python3
"""
Seed synthetic OHLCV minute-bar data into TimescaleDB for integration testing.

Generates 30 trading days of realistic 1-minute candle data for 10 major
Indian equity symbols (indices + top Nifty 50 constituents).

Usage:
    python scripts/seed_market_data.py [--days 30] [--host localhost] [--port 5432]
    python scripts/seed_market_data.py --days 60 --aggregate

Requires: psycopg2-binary  (pip install psycopg2-binary)
"""

import argparse
import math
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone

try:
    import psycopg2
    from psycopg2.extras import execute_values
except ImportError:
    print("ERROR: psycopg2-binary is required.  pip install psycopg2-binary")
    sys.exit(1)

# ──────────────────────────────────────────────────────────────────
# Symbol definitions with realistic base prices and volatility
# ──────────────────────────────────────────────────────────────────
SYMBOLS = {
    # Indices (for reference / index-level testing)
    "NSE:NIFTY50":       {"base_price": 22500.0, "daily_vol": 0.012, "avg_vol": 500000},
    "NSE:NIFTYBANK":     {"base_price": 48000.0, "daily_vol": 0.015, "avg_vol": 350000},
    # Nifty 50 equities — use -EQ suffix to match backtester symbol format
    "NSE:RELIANCE-EQ":   {"base_price": 2850.0,  "daily_vol": 0.018, "avg_vol": 2000000},
    "NSE:HDFCBANK-EQ":   {"base_price": 1620.0,  "daily_vol": 0.014, "avg_vol": 1800000},
    "NSE:TCS-EQ":        {"base_price": 3950.0,  "daily_vol": 0.013, "avg_vol": 800000},
    "NSE:INFY-EQ":       {"base_price": 1750.0,  "daily_vol": 0.014, "avg_vol": 1200000},
    "NSE:ICICIBANK-EQ":  {"base_price": 1050.0,  "daily_vol": 0.016, "avg_vol": 1500000},
    "NSE:BHARTIARTL-EQ": {"base_price": 1650.0,  "daily_vol": 0.018, "avg_vol": 900000},
    "NSE:SBIN-EQ":       {"base_price": 780.0,   "daily_vol": 0.017, "avg_vol": 2500000},
    "NSE:ITC-EQ":        {"base_price": 470.0,   "daily_vol": 0.012, "avg_vol": 3000000},
}

# Indian market hours: 09:15 - 15:30 IST  (375 minutes)
MARKET_OPEN_H, MARKET_OPEN_M = 9, 15
MARKET_CLOSE_H, MARKET_CLOSE_M = 15, 30
IST = timezone(timedelta(hours=5, minutes=30))


def trading_days(n_days: int) -> list[datetime]:
    """Return the last n_days trading days (Mon-Fri), ending yesterday."""
    days = []
    d = datetime.now(IST).date() - timedelta(days=1)
    while len(days) < n_days:
        if d.weekday() < 5:          # Mon=0 .. Fri=4
            days.append(d)
        d -= timedelta(days=1)
    days.reverse()
    return days


def generate_day_candles(
    symbol: str,
    day: datetime,
    prev_close: float,
    daily_vol: float,
    avg_vol: int,
) -> tuple[list[tuple], float]:
    """
    Generate 375 one-minute OHLCV candles for a single trading day.

    Uses geometric-Brownian-motion-style random walk with intraday
    volume profile (U-shaped: high at open/close, low at midday).

    Returns (rows, last_close) where each row is:
        (ts, symbol, open, high, low, close, volume)
    """
    rows = []
    price = prev_close
    minute_vol = daily_vol / math.sqrt(375)   # per-minute volatility

    t = datetime(day.year, day.month, day.day,
                 MARKET_OPEN_H, MARKET_OPEN_M, tzinfo=IST)
    end = datetime(day.year, day.month, day.day,
                   MARKET_CLOSE_H, MARKET_CLOSE_M, tzinfo=IST)

    total_minutes = int((end - t).total_seconds() / 60)

    for i in range(total_minutes):
        ts = t + timedelta(minutes=i)

        # Random return with slight mean-reversion
        ret = random.gauss(0, minute_vol)
        o = price
        c = o * (1 + ret)

        # Intraday extremes
        spread = abs(ret) * o * random.uniform(0.3, 1.5)
        h = max(o, c) + spread * random.uniform(0, 1)
        l = min(o, c) - spread * random.uniform(0, 1)

        # U-shaped volume profile
        frac = i / max(total_minutes - 1, 1)
        vol_mult = 2.5 - 3.0 * frac * (1 - frac) * 4   # higher at edges
        vol_mult = max(vol_mult, 0.3)
        vol = max(1, int(avg_vol / total_minutes * vol_mult *
                         random.uniform(0.5, 1.5)))

        rows.append((ts, symbol, round(o, 2), round(h, 2),
                      round(l, 2), round(c, 2), vol))
        price = c

    return rows, price


def seed_data(conn, n_days: int):
    """Generate and insert synthetic data for all symbols."""
    cur = conn.cursor()

    # Ensure schema exists
    cur.execute("SET search_path TO market_data, public;")
    conn.commit()

    total_rows = 0

    for symbol, cfg in SYMBOLS.items():
        print(f"  Generating {n_days} days for {symbol} ...", end=" ", flush=True)

        all_rows = []
        prev_close = cfg["base_price"]

        for day in trading_days(n_days):
            day_rows, prev_close = generate_day_candles(
                symbol, day, prev_close,
                cfg["daily_vol"], cfg["avg_vol"],
            )
            all_rows.extend(day_rows)

        # Bulk upsert using ON CONFLICT
        execute_values(
            cur,
            """
            INSERT INTO market_data.ohlcv_1m (ts, symbol, o, h, l, c, v)
            VALUES %s
            ON CONFLICT (ts, symbol) DO UPDATE SET
                o = EXCLUDED.o,
                h = EXCLUDED.h,
                l = EXCLUDED.l,
                c = EXCLUDED.c,
                v = EXCLUDED.v
            """,
            all_rows,
            page_size=5000,
        )
        conn.commit()
        print(f"{len(all_rows):,} rows")
        total_rows += len(all_rows)

    print(f"\n  Total rows inserted: {total_rows:,}")

    # Quick sanity check
    cur.execute("""
        SELECT symbol, COUNT(*), MIN(ts), MAX(ts)
        FROM market_data.ohlcv_1m
        GROUP BY symbol
        ORDER BY symbol
    """)
    print("\n  Verification:")
    for row in cur.fetchall():
        print(f"    {row[0]:20s}  rows={row[1]:>8,}  "
              f"from={row[2]}  to={row[3]}")

    cur.close()


def aggregate_timeframes(conn):
    """Aggregate 1m data into 5m, 15m, 1h, and daily timeframes.

    Uses the same time_bucket() SQL as scripts/aggregate_timeframes.py.
    """
    cur = conn.cursor()
    cur.execute("SET search_path TO market_data, public;")
    conn.commit()

    targets = [
        ("ohlcv_5m", "5 minutes"),
        ("ohlcv_15m", "15 minutes"),
        ("ohlcv_1h", "1 hour"),
        ("ohlcv_daily", "1 day"),
    ]

    print("\n  Aggregating higher timeframes...")
    for table, interval in targets:
        start = time.time()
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
            GROUP BY bucket, symbol
            HAVING count(*) > 0
            ON CONFLICT (ts, symbol) DO UPDATE SET
                o = EXCLUDED.o, h = EXCLUDED.h,
                l = EXCLUDED.l, c = EXCLUDED.c, v = EXCLUDED.v
        """
        try:
            cur.execute(sql)
            rows = cur.rowcount
            conn.commit()
            elapsed = time.time() - start
            print(f"    {table:20s} {rows:>8,} rows ({elapsed:.1f}s)")
        except Exception as e:
            print(f"    {table:20s} FAILED: {e}")
            conn.rollback()

    cur.close()


def main():
    parser = argparse.ArgumentParser(description="Seed synthetic market data")
    parser.add_argument("--days", type=int, default=30,
                        help="Number of trading days to generate (default: 30)")
    parser.add_argument("--aggregate", action="store_true",
                        help="Also populate 5m/15m/1h/daily from seeded 1m data")
    parser.add_argument("--host", default=os.getenv("POSTGRES_HOST", "localhost"))
    parser.add_argument("--port", type=int,
                        default=int(os.getenv("POSTGRES_PORT", "5432")))
    parser.add_argument("--db", default=os.getenv("POSTGRES_DB", "trading_db"))
    parser.add_argument("--user", default=os.getenv("POSTGRES_USER", "chetak"))
    parser.add_argument("--password",
                        default=os.getenv("POSTGRES_PASSWORD", "change-me-local"))
    args = parser.parse_args()

    print(f"Connecting to {args.host}:{args.port}/{args.db} as {args.user}...")
    conn = psycopg2.connect(
        host=args.host, port=args.port,
        dbname=args.db, user=args.user, password=args.password,
    )
    print(f"Connected. Seeding {args.days} trading days for "
          f"{len(SYMBOLS)} symbols...\n")

    try:
        seed_data(conn, args.days)
        if args.aggregate:
            aggregate_timeframes(conn)
    finally:
        conn.close()

    print("\nSeed complete.")


if __name__ == "__main__":
    main()

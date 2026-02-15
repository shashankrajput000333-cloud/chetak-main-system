#!/usr/bin/env python3
"""
Seed synthetic OHLCV minute-bar data into TimescaleDB for integration testing.

Generates 30 trading days of realistic 1-minute candle data for 5 major
Indian equity symbols (NIFTY, BANKNIFTY, RELIANCE, HDFCBANK, TCS).

Usage:
    python scripts/seed_market_data.py [--days 30] [--host localhost] [--port 5432]

Requires: psycopg2-binary  (pip install psycopg2-binary)
"""

import argparse
import math
import os
import random
import sys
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
    "NSE:NIFTY50":   {"base_price": 22500.0, "daily_vol": 0.012, "avg_vol": 500000},
    "NSE:BANKNIFTY": {"base_price": 48000.0, "daily_vol": 0.015, "avg_vol": 350000},
    "NSE:RELIANCE":  {"base_price": 2850.0,  "daily_vol": 0.018, "avg_vol": 2000000},
    "NSE:HDFCBANK":  {"base_price": 1620.0,  "daily_vol": 0.014, "avg_vol": 1800000},
    "NSE:TCS":       {"base_price": 3950.0,  "daily_vol": 0.013, "avg_vol": 800000},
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


def main():
    parser = argparse.ArgumentParser(description="Seed synthetic market data")
    parser.add_argument("--days", type=int, default=30,
                        help="Number of trading days to generate (default: 30)")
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
    finally:
        conn.close()

    print("\nSeed complete.")


if __name__ == "__main__":
    main()

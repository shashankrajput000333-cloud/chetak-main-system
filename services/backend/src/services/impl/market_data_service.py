"""Concrete MarketDataService — candles, gaps, pipeline status, bhavcopy."""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from ...core.error_handling import NotFoundError
from ..base import CandleData, MarketDataService, RedisReader, TaskDispatcher

logger = logging.getLogger(__name__)

# IST timezone offset
_IST = timezone(timedelta(hours=5, minutes=30))


class MarketDataServiceImpl(MarketDataService):
    """Candle queries, gap detection, and market data reads.

    Takes an asyncpg pool for direct OHLCV queries and a ``RedisReader``
    for bhavcopy/scanner reads.  No infra-level imports at module scope.
    """

    def __init__(
        self,
        db_pool: Any,  # asyncpg.Pool — typed as Any to avoid Q-Logic import
        redis_reader: RedisReader | None = None,
        task_dispatcher: TaskDispatcher | None = None,
    ) -> None:
        self._pool = db_pool
        self._redis = redis_reader
        self._tasks = task_dispatcher

    async def get_candles(
        self,
        symbol: str,
        interval: str = "1m",
        start: str | None = None,
        end: str | None = None,
        limit: int = 5000,
    ) -> list[CandleData]:
        table_map = {
            "1m": "ohlcv_1m", "5m": "ohlcv_5m", "15m": "ohlcv_15m",
            "1h": "ohlcv_1h", "1d": "ohlcv_daily",
        }
        table = table_map.get(interval, "ohlcv_1m")

        now = datetime.now(UTC)
        start_dt = datetime.fromisoformat(start) if start else (now - timedelta(hours=24))
        end_dt = datetime.fromisoformat(end) if end else now

        rows = await self._pool.fetch(
            f"SELECT timestamp, open, high, low, close, volume "  # noqa: S608
            f"FROM {table} WHERE symbol = $1 AND timestamp >= $2 AND timestamp <= $3 "
            f"ORDER BY timestamp ASC LIMIT $4",
            symbol, start_dt, end_dt, limit,
        )
        return [
            CandleData(
                timestamp=str(r["timestamp"]),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=int(r.get("volume", 0)),
            )
            for r in rows
        ]

    async def detect_gaps(
        self, symbol: str, interval: str = "1m", date: str | None = None,
    ) -> list[dict[str, Any]]:
        target_date = datetime.fromisoformat(date).date() if date else datetime.now(_IST).date()
        start_dt = datetime.combine(target_date, datetime.min.time(), tzinfo=_IST).replace(hour=9, minute=15)
        end_dt = start_dt.replace(hour=15, minute=30)

        rows = await self._pool.fetch(
            """
            SELECT gs.ts AS expected, d.timestamp AS actual
            FROM generate_series($1::timestamptz, $2::timestamptz, '1 minute'::interval) gs(ts)
            LEFT JOIN ohlcv_1m d ON d.symbol = $3 AND d.timestamp = gs.ts
            WHERE d.timestamp IS NULL
              AND EXTRACT(DOW FROM gs.ts) NOT IN (0, 6)
              AND gs.ts::time >= '09:15'::time
              AND gs.ts::time < '15:30'::time
            ORDER BY gs.ts
            """,
            start_dt, end_dt, symbol,
        )
        return [{"expected": str(r["expected"]), "actual": None} for r in rows]

    async def get_pipeline_status(self) -> dict[str, Any]:
        row = await self._pool.fetchrow(
            """
            SELECT
                (SELECT MAX(timestamp) FROM ohlcv_1m) AS latest_1m,
                (SELECT COUNT(*) FROM ohlcv_1m WHERE timestamp >= NOW() - INTERVAL '1 hour') AS count_1h,
                (SELECT MAX(timestamp) FROM ohlcv_daily) AS latest_daily,
                (SELECT COUNT(*) FROM ohlcv_daily) AS total_daily
            """
        )
        return {
            "latest_1m": str(row["latest_1m"]) if row and row["latest_1m"] else None,
            "count_last_1h": int(row["count_1h"]) if row else 0,
            "latest_daily": str(row["latest_daily"]) if row and row["latest_daily"] else None,
            "total_daily": int(row["total_daily"]) if row else 0,
        }

    async def get_fundamentals(self, symbol: str) -> dict[str, Any]:
        row = await self._pool.fetchrow(
            "SELECT * FROM fundamental_data WHERE symbol = $1", symbol,
        )
        if not row:
            raise NotFoundError("Fundamentals", symbol)
        return {
            "symbol": row["symbol"],
            "pe_ratio": float(row["pe_ratio"]) if row.get("pe_ratio") else None,
            "pb_ratio": float(row["pb_ratio"]) if row.get("pb_ratio") else None,
            "market_cap": float(row["market_cap"]) if row.get("market_cap") else None,
            "sector": row.get("sector", ""),
            "industry": row.get("industry", ""),
            "high_52w": float(row["high_52w"]) if row.get("high_52w") else None,
            "low_52w": float(row["low_52w"]) if row.get("low_52w") else None,
        }

    async def get_bhavcopy(self, date: str | None = None) -> dict[str, Any]:
        if self._redis is None:
            return {"date": date or "", "entries": []}

        import orjson
        date_str = date or datetime.now(_IST).strftime("%Y-%m-%d")
        raw = await self._redis.get(3, f"bhavcopy:{date_str}")
        if not raw:
            return {"date": date_str, "entries": []}

        data = orjson.loads(raw)
        entries = data if isinstance(data, list) else data.get("entries", [])
        return {"date": date_str, "entries": entries}

    async def get_premarket_scanner(self, date: str | None = None) -> dict[str, Any]:
        if self._redis is None:
            return {"date": date or "", "signals": []}

        import orjson
        date_str = date or datetime.now(_IST).strftime("%Y-%m-%d")
        raw = await self._redis.get(3, f"scanner:premarket:{date_str}")
        if not raw:
            return {"date": date_str, "signals": []}

        data = orjson.loads(raw)
        return {"date": date_str, "signals": data if isinstance(data, list) else data.get("signals", [])}

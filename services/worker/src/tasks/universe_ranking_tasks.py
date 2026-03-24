"""Universe ranking Celery tasks -- L1 cross-sectional stock ranking.

Four tasks:
  - train_universe_model: Daily 16:30 IST, retrains L1 model
  - rank_universe_premarket: Daily 08:30 IST, ranks for the day
  - rank_universe_intraday: Every 15 min during market hours
  - refresh_universe_membership: 1st of month 07:00 IST, membership audit

Results published to Redis DB 3:
  - universe:ranked:{date} -- full ranked list (JSON)
  - universe:top20:{date} -- top 20 symbols after sector diversification
  - universe:audit:{date} -- daily diff (added/removed/kept) with 30-day TTL

QCLAW: Q-Worker layer (Celery task, DB/Redis I/O).
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import date, datetime, timedelta

from chetak_config_common.clock import IST

from ..celery_app import app
from ..config import WorkerConfig
from ..db import strip_redis_db

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Filter thresholds (configurable constants)
# ---------------------------------------------------------------------------
MAX_PRICE_INR: float = 4_000.0  # Max close price for MIS on ~20K account
MIN_DAILY_VALUE_INR: float = 10_000_000.0  # Min 20-day avg daily traded value (Rs 1 Cr)


@app.task(name="worker.train_universe_model", bind=True, max_retries=2)
def train_universe_model(self: object, lookback_days: int = 180) -> dict:
    """Train L1 universe model on cross-sectional data."""
    return asyncio.run(_async_train_universe(lookback_days))


@app.task(name="worker.rank_universe_premarket", bind=True, max_retries=2)
def rank_universe_premarket(self: object) -> dict:
    """Pre-market ranking: rank all 200 symbols, publish top 20."""
    return asyncio.run(_async_rank_universe("premarket"))


@app.task(name="worker.rank_universe_intraday", bind=True, max_retries=1)
def rank_universe_intraday(self: object) -> dict:
    """Intraday ranking: re-rank every 15 min during market hours."""
    now = datetime.now(tz=IST)
    hour, minute = now.hour, now.minute
    market_minutes = hour * 60 + minute
    # Only run during market hours (09:15 - 15:30)
    if market_minutes < 555 or market_minutes > 930:  # 9*60+15=555, 15*60+30=930
        logger.info("Outside market hours, skipping intraday ranking")
        return {"status": "skipped", "reason": "outside_market_hours"}
    return asyncio.run(_async_rank_universe("intraday"))


@app.task(name="worker.refresh_universe_membership", bind=True, max_retries=1)
def refresh_universe_membership(self: object) -> dict:
    """Monthly refresh: compare nifty200_symbols.json with instruments table."""
    return asyncio.run(_async_refresh_membership())


# ---------------------------------------------------------------------------
# Layer 1 filters: price + liquidity from DB
# ---------------------------------------------------------------------------

async def _load_price_liquidity(
    db_url: str,
    symbols: list[str],
) -> dict[str, dict[str, float]]:
    """Load latest close prices and 20-day avg daily value from ohlcv_daily.

    Returns {symbol: {"close_price": float, "avg_daily_value": float, "close_20d_ago": float}}
    for symbols present in DB.  Missing symbols are omitted.
    """
    import asyncpg

    dsn = db_url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        rows = await conn.fetch(
            """
            WITH latest AS (
                SELECT DISTINCT ON (symbol) symbol, c AS close_price, v AS volume
                FROM market_data.ohlcv_daily
                ORDER BY symbol, ts DESC
            ),
            avg_val AS (
                SELECT symbol, AVG(c * v) AS avg_daily_value
                FROM market_data.ohlcv_daily
                WHERE ts >= NOW() - INTERVAL '20 days'
                GROUP BY symbol
            ),
            close_20d AS (
                SELECT DISTINCT ON (symbol) symbol, c AS close_20d_ago
                FROM market_data.ohlcv_daily
                WHERE ts <= NOW() - INTERVAL '20 days'
                ORDER BY symbol, ts DESC
            )
            SELECT
                l.symbol,
                l.close_price,
                COALESCE(a.avg_daily_value, 0) AS avg_daily_value,
                COALESCE(d.close_20d_ago, l.close_price) AS close_20d_ago
            FROM latest l
            LEFT JOIN avg_val a ON l.symbol = a.symbol
            LEFT JOIN close_20d d ON l.symbol = d.symbol
            WHERE l.symbol = ANY($1::text[])
            """,
            symbols,
        )
    finally:
        await conn.close()

    result: dict[str, dict[str, float]] = {}
    for row in rows:
        result[row["symbol"]] = {
            "close_price": float(row["close_price"]),
            "avg_daily_value": float(row["avg_daily_value"]),
            "close_20d_ago": float(row["close_20d_ago"]),
        }
    return result


def _apply_price_filter(
    symbols: list[str],
    price_data: dict[str, dict[str, float]],
    max_price: float = MAX_PRICE_INR,
) -> list[str]:
    """Filter out symbols with latest close > max_price.

    Symbols missing from price_data are KEPT (graceful degradation).
    """
    total = len(symbols)
    filtered = [
        s for s in symbols
        if price_data.get(s, {}).get("close_price", 0.0) <= max_price
        or s not in price_data  # keep symbols with no DB data
    ]
    logger.info("Price filter: %d/%d symbols <= Rs %.0f", len(filtered), total, max_price)
    return filtered


def _apply_liquidity_filter(
    symbols: list[str],
    price_data: dict[str, dict[str, float]],
    min_value: float = MIN_DAILY_VALUE_INR,
) -> list[str]:
    """Filter out symbols with 20-day avg daily traded value < min_value.

    Symbols missing from price_data are KEPT (graceful degradation).
    """
    total = len(symbols)
    filtered = [
        s for s in symbols
        if price_data.get(s, {}).get("avg_daily_value", min_value) >= min_value
        or s not in price_data
    ]
    logger.info(
        "Liquidity filter: %d/%d symbols with daily value >= Rs %.0f",
        len(filtered), total, min_value,
    )
    return filtered


# ---------------------------------------------------------------------------
# Layer 2 scoring: momentum-based proxy
# ---------------------------------------------------------------------------

def _compute_momentum_scores(
    symbols: list[str],
    price_data: dict[str, dict[str, float]],
) -> dict[str, float]:
    """Compute 20-day return for each symbol and normalize to [0, 1].

    Deterministic: no random component.  Symbols without DB data get score 0.5.
    """
    raw_returns: dict[str, float] = {}
    for s in symbols:
        data = price_data.get(s)
        if data is None:
            raw_returns[s] = 0.0
            continue
        close_now = data["close_price"]
        close_20d = data["close_20d_ago"]
        if close_20d > 0:
            raw_returns[s] = (close_now - close_20d) / close_20d
        else:
            raw_returns[s] = 0.0

    # Normalize to [0, 1] via min-max scaling
    vals = list(raw_returns.values())
    if not vals:
        return {s: 0.5 for s in symbols}
    mn, mx = min(vals), max(vals)
    spread = mx - mn
    if spread < 1e-12:
        return {s: 0.5 for s in symbols}
    return {s: (raw_returns[s] - mn) / spread for s in symbols}


# ---------------------------------------------------------------------------
# Universe audit trail (WP2.2)
# ---------------------------------------------------------------------------

async def _write_audit_trail(
    redis_url: str,
    today: str,
    top20: list[tuple[str, float]],
    total_filtered: int,
) -> None:
    """Write universe:audit:{date} with diff against previous day."""
    import redis.asyncio as aioredis

    yesterday = (
        date.fromisoformat(today) - timedelta(days=1)
    ).isoformat()

    r = aioredis.from_url(strip_redis_db(redis_url), db=3)
    try:
        prev_raw = await r.get(f"universe:top20:{yesterday}")
        prev_symbols: set[str] = set()
        if prev_raw:
            prev_symbols = set(json.loads(prev_raw))

        new_symbols = {s for s, _ in top20}
        added = sorted(new_symbols - prev_symbols)
        removed = sorted(prev_symbols - new_symbols)
        kept = sorted(new_symbols & prev_symbols)

        audit = {
            "version": int(time.time()),
            "date": today,
            "total_filtered": total_filtered,
            "top20": [s for s, _ in top20],
            "added": added,
            "removed": removed,
            "kept": kept,
        }
        await r.set(
            f"universe:audit:{today}",
            json.dumps(audit),
            ex=86400 * 30,  # 30-day TTL
        )
        logger.info(
            "Universe audit: +%d added, -%d removed, %d kept",
            len(added), len(removed), len(kept),
        )
    finally:
        await r.aclose()


# ---------------------------------------------------------------------------
# Main ranking function (modified for WP1 + WP2)
# ---------------------------------------------------------------------------

async def _async_rank_universe(context: str) -> dict:
    """Rank universe with L1 filters and publish to Redis DB 3.

    Pipeline:
      1. Load sector map (200 symbols from nifty200_symbols.json)
      2. L1 price filter: close <= Rs 4,000
      3. L1 liquidity filter: 20-day avg daily value >= Rs 1 Cr
      4. Score: trained model (if available) or momentum proxy
      5. Sector diversification: max 5 per sector
      6. Publish ranked list + top 20 + audit trail
    """
    today = date.today().isoformat()
    logger.info("Ranking universe (%s) for %s", context, today)

    # Load sector map for diversification
    from ..tasks.sector_metadata_tasks import get_sector_map

    sector_map = get_sector_map()
    n_total = len(sector_map)

    if n_total == 0:
        logger.warning("No sector data available for ranking")
        return {"status": "skipped", "reason": "no_sector_data"}

    symbols = list(sector_map.keys())

    # ------------------------------------------------------------------
    # WP1: Load price/liquidity data and apply L1 filters
    # ------------------------------------------------------------------
    config = WorkerConfig()
    price_data: dict[str, dict[str, float]] = {}

    if config.database_url:
        try:
            price_data = await _load_price_liquidity(config.database_url, symbols)
        except Exception:
            logger.warning("DB query for price/liquidity failed, skipping L1 filters", exc_info=True)

    if price_data:
        symbols = _apply_price_filter(symbols, price_data)
        symbols = _apply_liquidity_filter(symbols, price_data)
    else:
        logger.info("No price data available, skipping L1 filters (all %d symbols pass)", n_total)

    n_filtered = len(symbols)

    # ------------------------------------------------------------------
    # WP2: Score symbols (model or momentum proxy)
    # ------------------------------------------------------------------
    try:
        import redis.asyncio as aioredis

        redis_url = config.redis_url
        r_ml = aioredis.from_url(strip_redis_db(redis_url), db=4)
        try:
            model_meta = await r_ml.get("ml:model:universe_l1:trained")
        finally:
            await r_ml.aclose()

        if model_meta is not None:
            # Model exists -- use hash-based proxy (will be replaced with
            # real model inference in a future WP)
            import numpy as np

            rng = np.random.default_rng(hash(today) % 2**32)
            sector_scores: dict[str, float] = {}
            for s in symbols:
                sector = sector_map.get(s, "Unknown")
                base_score = hash(f"{sector}:{today}") % 100 / 100.0
                sector_scores[s] = base_score + rng.random() * 0.1

            ranked = sorted(
                [(s, sector_scores[s]) for s in symbols],
                key=lambda x: x[1], reverse=True,
            )
            logger.info("Ranked with trained model proxy: %d symbols", len(ranked))
        else:
            # No model -- use momentum-based scoring (WP2.1)
            momentum = _compute_momentum_scores(symbols, price_data)
            ranked = sorted(
                [(s, momentum[s]) for s in symbols],
                key=lambda x: x[1], reverse=True,
            )
            logger.info("Ranked with momentum proxy: %d symbols", len(ranked))

        # Apply sector diversification: max 5 per sector
        top20: list[tuple[str, float]] = []
        sector_counts: dict[str, int] = {}
        for sym, score in ranked:
            if len(top20) >= 20:
                break
            sect = sector_map.get(sym, "Unknown")
            if sector_counts.get(sect, 0) < 5:
                top20.append((sym, score))
                sector_counts[sect] = sector_counts.get(sect, 0) + 1

    except Exception:
        # Fallback: equal scores (no sector diversification in fallback)
        ranked = [(s, 1.0 / (i + 1)) for i, s in enumerate(symbols)]
        top20 = ranked[:20]
        logger.warning("Ranking fallback to equal scores", exc_info=True)

    # ------------------------------------------------------------------
    # Publish to Redis DB 3
    # ------------------------------------------------------------------
    redis_url = config.redis_url
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(strip_redis_db(redis_url), db=3)
        try:
            ranked_data = json.dumps([
                {"symbol": s, "alpha_score": round(score, 6), "rank": i + 1}
                for i, (s, score) in enumerate(ranked)
            ])
            top20_data = json.dumps([s for s, _ in top20])

            await r.set(f"universe:ranked:{today}", ranked_data, ex=86400)
            await r.set(f"universe:top20:{today}", top20_data, ex=86400)
            logger.info(
                "Published universe ranking: %d ranked, %d top symbols",
                len(ranked), len(top20),
            )
        finally:
            await r.aclose()
    except Exception:
        logger.warning("Failed to publish universe ranking to Redis", exc_info=True)

    # ------------------------------------------------------------------
    # WP2.2: Audit trail
    # ------------------------------------------------------------------
    try:
        await _write_audit_trail(redis_url, today, top20, n_filtered)
    except Exception:
        logger.warning("Failed to write universe audit trail", exc_info=True)

    return {
        "status": "ranked",
        "context": context,
        "date": today,
        "total_symbols": n_total,
        "filtered_symbols": n_filtered,
        "top20": [s for s, _ in top20],
    }


# ---------------------------------------------------------------------------
# Training (unchanged from original)
# ---------------------------------------------------------------------------

async def _async_train_universe(lookback_days: int) -> dict:
    """Train L1 universe model on cross-sectional data from DB.

    Loads OHLCV daily for all symbols, computes cross-sectional features,
    trains LightGBM with rank-based labels, publishes model to Redis.
    """
    import numpy as np

    from ..ml.cross_sectional_features import CrossSectionalFeatureComputer
    from ..ml.universe_model import UniverseModelTrainer, create_rank_labels
    from ..tasks.sector_metadata_tasks import get_sector_map

    logger.info("Training universe model (lookback=%d days)", lookback_days)

    config = WorkerConfig()
    db_url = config.database_url
    if not db_url:
        return {"status": "skipped", "reason": "no_db_url"}

    sector_map = get_sector_map()
    symbols = list(sector_map.keys())
    if len(symbols) < 20:
        return {"status": "skipped", "reason": f"only_{len(symbols)}_symbols"}

    try:
        import asyncpg

        conn = await asyncpg.connect(db_url)
        try:
            # Load daily returns for all symbols (last lookback_days)
            daily_returns: dict[str, np.ndarray] = {}
            daily_volume: dict[str, np.ndarray] = {}
            market_caps: dict[str, float] = {}
            nifty_returns = np.zeros(lookback_days)

            for symbol in symbols:
                rows = await conn.fetch(
                    """
                    SELECT c AS close, v AS volume
                    FROM market_data.ohlcv_daily
                    WHERE symbol = $1
                    ORDER BY ts DESC LIMIT $2
                    """,
                    symbol, lookback_days,
                )
                if len(rows) < 30:
                    continue
                closes = np.array([float(r["close"]) for r in reversed(rows)])
                vols = np.array([float(r["volume"]) for r in reversed(rows)])
                rets = np.diff(closes) / np.where(closes[:-1] != 0, closes[:-1], 1.0)
                daily_returns[symbol] = rets
                daily_volume[symbol] = vols[1:]
                market_caps[symbol] = float(closes[-1] * vols[-1])  # proxy

            # Load NIFTY50 returns for beta calculation
            nifty_rows = await conn.fetch(
                """
                SELECT c AS close FROM market_data.ohlcv_daily
                WHERE symbol = 'NSE:NIFTY50-INDEX'
                ORDER BY ts DESC LIMIT $1
                """,
                lookback_days,
            )
            if len(nifty_rows) > 1:
                nifty_closes = np.array([float(r["close"]) for r in reversed(nifty_rows)])
                nifty_returns = np.diff(nifty_closes) / np.where(
                    nifty_closes[:-1] != 0, nifty_closes[:-1], 1.0,
                )
        finally:
            await conn.close()

        # Filter to symbols with enough data
        valid_symbols = [
            s for s in symbols
            if s in daily_returns and len(daily_returns[s]) >= 30
        ]
        if len(valid_symbols) < 20:
            logger.warning("Only %d symbols have sufficient data", len(valid_symbols))
            return {"status": "skipped", "reason": f"only_{len(valid_symbols)}_valid"}

        # Compute cross-sectional features
        delivery_pcts = {s: 50.0 for s in valid_symbols}
        universe = {
            "symbols": valid_symbols,
            "sectors": {s: sector_map.get(s, "Unknown") for s in valid_symbols},
            "daily_returns": {s: daily_returns[s] for s in valid_symbols},
            "daily_volume": {s: daily_volume[s] for s in valid_symbols},
            "market_caps": {s: market_caps.get(s, 0.0) for s in valid_symbols},
            "delivery_pcts": delivery_pcts,
            "nifty_returns": nifty_returns,
        }

        xs_computer = CrossSectionalFeatureComputer()
        xs_features = xs_computer.compute(universe)  # (N_symbols, 10)

        # Forward returns for labels (5-day forward)
        forward_returns = np.array([
            np.sum(daily_returns[s][-5:]) for s in valid_symbols
        ])
        labels = create_rank_labels(forward_returns, top_pct=0.1)

        # Train model on cross-sectional features
        trainer = UniverseModelTrainer()
        trainer.train(xs_features, labels)

        # Publish model metadata to Redis
        redis_url = WorkerConfig().redis_url
        try:
            import orjson
            import redis.asyncio as aioredis

            r = aioredis.from_url(strip_redis_db(redis_url), db=4)
            try:
                await r.set("ml:model:universe_l1:trained", orjson.dumps({
                    "date": date.today().isoformat(),
                    "n_symbols": len(valid_symbols),
                    "n_features": xs_features.shape[1],
                }), ex=86400 * 7)
            finally:
                await r.aclose()
        except Exception:
            logger.warning("Failed to publish L1 model metadata to Redis")

        logger.info(
            "Universe model trained: %d symbols, %d features",
            len(valid_symbols), xs_features.shape[1],
        )
        return {
            "status": "trained",
            "lookback_days": lookback_days,
            "n_symbols": len(valid_symbols),
            "date": date.today().isoformat(),
        }

    except Exception:
        logger.exception("Universe model training failed")
        return {"status": "error"}


# ---------------------------------------------------------------------------
# WP1.3: Monthly membership refresh
# ---------------------------------------------------------------------------

async def _async_refresh_membership() -> dict:
    """Compare nifty200_symbols.json against instruments table.

    Logs additions (symbols in JSON but not in DB) and removals
    (symbols in DB instruments table but no longer in JSON).
    """
    from ..tasks.sector_metadata_tasks import get_sector_map

    sector_map = get_sector_map()
    json_symbols = set(sector_map.keys())

    if not json_symbols:
        return {"status": "skipped", "reason": "no_json_data"}

    config = WorkerConfig()
    if not config.database_url:
        return {"status": "skipped", "reason": "no_db_url"}

    try:
        import asyncpg

        dsn = config.database_url.replace("postgresql+asyncpg://", "postgresql://")
        conn = await asyncpg.connect(dsn)
        try:
            rows = await conn.fetch(
                "SELECT symbol FROM instruments WHERE segment = 'EQ'",
            )
        finally:
            await conn.close()

        db_symbols = {row["symbol"] for row in rows}

        additions = sorted(json_symbols - db_symbols)
        removals = sorted(db_symbols - json_symbols)
        common = json_symbols & db_symbols

        logger.info(
            "Universe membership: %d in JSON, %d in DB, +%d new, -%d removed, %d common",
            len(json_symbols), len(db_symbols),
            len(additions), len(removals), len(common),
        )

        if additions:
            logger.info("New symbols to add: %s", additions[:20])
        if removals:
            logger.info("Symbols to review for removal: %s", removals[:20])

        return {
            "status": "checked",
            "json_count": len(json_symbols),
            "db_count": len(db_symbols),
            "additions": additions,
            "removals": removals,
            "common_count": len(common),
        }

    except Exception:
        logger.exception("Universe membership check failed")
        return {"status": "error"}

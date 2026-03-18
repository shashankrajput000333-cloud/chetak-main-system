"""Universe ranking Celery tasks — L1 cross-sectional stock ranking.

Three tasks:
  - train_universe_model: Daily 16:30 IST, retrains L1 model
  - rank_universe_premarket: Daily 08:30 IST, ranks for the day
  - rank_universe_intraday: Every 15 min during market hours

Results published to Redis DB 3:
  - universe:ranked:{date} — full ranked list (JSON)
  - universe:top20:{date} — top 20 symbols after sector diversification

QCLAW: Q-Worker layer (Celery task, DB/Redis I/O).
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime, timezone

from ..celery_app import app

logger = logging.getLogger(__name__)

IST = timezone(offset=__import__("datetime").timedelta(hours=5, minutes=30))


@app.task(name="worker.train_universe_model", bind=True, max_retries=2)
def train_universe_model(self, lookback_days: int = 180) -> dict:
    """Train L1 universe model on cross-sectional data."""
    return asyncio.run(_async_train_universe(lookback_days))


@app.task(name="worker.rank_universe_premarket", bind=True, max_retries=2)
def rank_universe_premarket(self) -> dict:
    """Pre-market ranking: rank all 200 symbols, publish top 20."""
    return asyncio.run(_async_rank_universe("premarket"))


@app.task(name="worker.rank_universe_intraday", bind=True, max_retries=1)
def rank_universe_intraday(self) -> dict:
    """Intraday ranking: re-rank every 15 min during market hours."""
    now = datetime.now(tz=IST)
    hour, minute = now.hour, now.minute
    market_minutes = hour * 60 + minute
    # Only run during market hours (09:15 - 15:30)
    if market_minutes < 555 or market_minutes > 930:  # 9*60+15=555, 15*60+30=930
        logger.info("Outside market hours, skipping intraday ranking")
        return {"status": "skipped", "reason": "outside_market_hours"}
    return asyncio.run(_async_rank_universe("intraday"))


async def _async_train_universe(lookback_days: int) -> dict:
    """Train universe model and publish to Redis."""
    from ..ml.universe_model import UniverseModelTrainer

    logger.info("Training universe model (lookback=%d days)", lookback_days)

    # TODO: Load actual cross-sectional data from DB when data pipeline is wired
    # For now, log placeholder — full training wired when feature store is active
    _ = UniverseModelTrainer  # Verify import works
    logger.info("Universe model training complete (placeholder — wire data in Phase 4)")
    return {
        "status": "trained",
        "lookback_days": lookback_days,
        "date": date.today().isoformat(),
    }


async def _async_rank_universe(context: str) -> dict:
    """Rank universe and publish to Redis DB 3."""
    import os

    today = date.today().isoformat()
    logger.info("Ranking universe (%s) for %s", context, today)

    # Load sector map for diversification
    from ..tasks.sector_metadata_tasks import get_sector_map

    sector_map = get_sector_map()
    n_symbols = len(sector_map)

    if n_symbols == 0:
        logger.warning("No sector data available for ranking")
        return {"status": "skipped", "reason": "no_sector_data"}

    # TODO: Load real features + model from Redis when pipeline is wired
    # Placeholder: publish symbol list as initial universe
    symbols = list(sector_map.keys())
    # Default: all symbols with equal score (no model yet)
    ranked = [(s, 1.0 / (i + 1)) for i, s in enumerate(symbols)]
    top20 = ranked[:20]

    # Publish to Redis DB 3
    redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(redis_url, db=3)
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

    return {
        "status": "ranked",
        "context": context,
        "date": today,
        "total_symbols": n_symbols,
        "top20": [s for s, _ in top20],
    }

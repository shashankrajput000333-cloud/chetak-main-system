"""Data tasks -- OHLCV aggregation, data cleanup."""
from __future__ import annotations
import logging
from ..celery_app import app

logger = logging.getLogger(__name__)


@app.task(name="worker.aggregate_ohlcv")
def aggregate_ohlcv(symbol: str | None = None, timeframe: str = "1m") -> dict:
    """Aggregate tick data into OHLCV candles."""
    logger.info("Aggregating OHLCV (%s, %s)...", symbol or "all", timeframe)
    # TODO: Query historical_ticks, compute OHLCV, insert into ohlcv_candles
    return {"status": "completed", "timeframe": timeframe, "candles_created": 0}


@app.task(name="worker.cleanup_old_data")
def cleanup_old_data(days: int = 90) -> dict:
    """Remove data older than retention period."""
    logger.info("Cleaning up data older than %d days...", days)
    # TODO: Delete from historical_ticks where timestamp < threshold
    return {"status": "completed", "rows_deleted": 0}

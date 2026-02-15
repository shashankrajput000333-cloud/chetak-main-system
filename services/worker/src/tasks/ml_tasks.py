"""ML model training Celery tasks.

Wraps ModelTrainer in Celery tasks for scheduled/on-demand training.
Scheduled via celery beat at 16:00 IST (after market close).
"""
from __future__ import annotations

import asyncio
import logging

from ..celery_app import app

logger = logging.getLogger(__name__)


async def _async_train_model(symbol: str, lookback_days: int) -> dict:
    """Async wrapper for ModelTrainer.train()."""
    from ..ml.model_trainer import ModelTrainer

    trainer = ModelTrainer()
    return await trainer.train(symbol=symbol, lookback_days=lookback_days)


@app.task(name="worker.train_model", bind=True, max_retries=2, default_retry_delay=300)
def train_model(self, symbol: str, lookback_days: int = 90) -> dict:
    """Train an ML model for the given symbol.

    Args:
        symbol: Trading symbol (e.g. "RELIANCE", "NIFTY")
        lookback_days: Number of days of historical data to use

    Returns:
        Model metadata dict with version, accuracy, and publish status.
    """
    logger.info("Celery task: training model for %s (%d days)", symbol, lookback_days)
    try:
        result = asyncio.get_event_loop().run_until_complete(
            _async_train_model(symbol, lookback_days)
        )
        logger.info("Model training result for %s: %s", symbol, result.get("status"))
        return result
    except Exception as exc:
        logger.exception("Model training failed for %s", symbol)
        raise self.retry(exc=exc)

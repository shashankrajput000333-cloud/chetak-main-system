"""ML model training Celery tasks.

Wraps ModelTrainer in Celery tasks for scheduled/on-demand training.
Scheduled via celery beat at 16:00 IST (after market close).

Supports both single-symbol and multi-symbol batch training via
Celery group() for parallel fan-out.
"""
from __future__ import annotations

import asyncio
import logging

from celery import group

from ..celery_app import app

logger = logging.getLogger(__name__)

# Default symbols for batch training (NIFTY 50 + BankNIFTY + top stocks)
DEFAULT_TRAINING_SYMBOLS = [
    "NIFTY",
    "BANKNIFTY",
    "RELIANCE",
    "TCS",
    "INFY",
    "HDFCBANK",
    "ICICIBANK",
    "SBIN",
    "BHARTIARTL",
    "ITC",
]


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
        result = asyncio.run(
            _async_train_model(symbol, lookback_days)
        )
        logger.info("Model training result for %s: %s", symbol, result.get("status"))
        return result
    except Exception as exc:
        logger.exception("Model training failed for %s", symbol)
        raise self.retry(exc=exc)


@app.task(name="worker.train_models_batch", bind=True)
def train_models_batch(
    self,
    symbols: list[str] | None = None,
    lookback_days: int = 90,
) -> dict:
    """Fan-out ML training across multiple symbols using Celery group().

    Dispatches one ``train_model`` task per symbol in parallel. Returns
    a summary dict with counts of published/skipped/failed models.

    Args:
        symbols: List of symbols to train. Defaults to DEFAULT_TRAINING_SYMBOLS.
        lookback_days: Days of historical data per symbol.
    """
    if symbols is None:
        symbols = DEFAULT_TRAINING_SYMBOLS

    logger.info(
        "Batch ML training: %d symbols, lookback=%d days",
        len(symbols),
        lookback_days,
    )

    # Fan-out: one train_model task per symbol
    job = group(
        train_model.s(symbol=sym, lookback_days=lookback_days)
        for sym in symbols
    )
    result = job.apply_async()
    # Wait for all sub-tasks (timeout 30min)
    results = result.get(timeout=1800, propagate=False)

    summary = {"total": len(symbols), "published": 0, "skipped": 0, "failed": 0}
    for i, res in enumerate(results):
        if isinstance(res, Exception):
            summary["failed"] += 1
            logger.error("Training failed for %s: %s", symbols[i], res)
        elif isinstance(res, dict):
            status = res.get("status", "")
            if status == "published":
                summary["published"] += 1
            elif status in ("skipped", "rejected"):
                summary["skipped"] += 1
            else:
                summary["failed"] += 1
        else:
            summary["failed"] += 1

    logger.info(
        "Batch training complete: %d published, %d skipped, %d failed",
        summary["published"],
        summary["skipped"],
        summary["failed"],
    )
    return summary

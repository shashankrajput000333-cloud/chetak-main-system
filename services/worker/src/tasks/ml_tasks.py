"""ML model training Celery tasks.

Wraps ModelTrainer in Celery tasks for scheduled/on-demand training.
Scheduled via celery beat at 16:00 IST (after market close).

Supports both single-symbol and multi-symbol batch training via
Celery group() for parallel fan-out.
"""
from __future__ import annotations

import asyncio
import logging

import numpy as np
from celery import group

from ..celery_app import app
from ..db import strip_redis_db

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


def _select_best_model(
    X: np.ndarray,
    y: np.ndarray,
    model_types: list[str] | None = None,
    n_cv_splits: int = 5,
    purge_pct: float = 0.01,
    embargo_pct: float = 0.01,
) -> dict:
    """Evaluate multiple model types and select the best by log loss.

    Uses PurgedTimeSeriesCV for proper time-series evaluation and
    proper scoring rules (Brier + log loss + calibration error).

    Args:
        X: Feature matrix (n_samples, n_features).
        y: Labels (n_samples,).
        model_types: List of trainer names from model_registry.
            Defaults to all available trainers.
        n_cv_splits: Number of CV folds.
        purge_pct: Purge percentage for PurgedTimeSeriesCV.
        embargo_pct: Embargo percentage for PurgedTimeSeriesCV.

    Returns:
        Dict with: model_type, model, scores, cv_splits, all_results.
    """
    from ..ml.model_registry import get_trainer, list_trainers
    from ..ml.purged_cv import PurgedTimeSeriesCV
    from ..ml.scoring import compute_all_scores

    if model_types is None:
        model_types = list_trainers()

    cv = PurgedTimeSeriesCV(
        n_splits=n_cv_splits,
        purge_pct=purge_pct,
        embargo_pct=embargo_pct,
    )

    all_results: list[dict] = []
    n_classes = len(np.unique(y))

    for model_type in model_types:
        try:
            trainer = get_trainer(model_type)
        except KeyError:
            logger.warning("Unknown model type: %s, skipping", model_type)
            continue

        # Cross-validate
        fold_scores: list[dict[str, float]] = []
        last_model = None

        for train_idx, test_idx in cv.split(X):
            X_train, X_test = X[train_idx], X[test_idx]
            y_train, y_test = y[train_idx], y[test_idx]

            model = trainer.train(X_train, y_train, eval_set=[(X_test, y_test)])
            last_model = model

            # Get probability predictions
            if hasattr(model, "predict_proba"):
                y_proba = model.predict_proba(X_test)
            else:
                y_pred = model.predict(X_test)
                y_proba = np.zeros((len(y_test), n_classes))
                for i, p in enumerate(y_pred):
                    y_proba[i, int(p)] = 1.0

            scores = compute_all_scores(y_test, y_proba)
            fold_scores.append(scores)

        # Average scores across folds
        avg_scores = {
            key: float(np.mean([s[key] for s in fold_scores]))
            for key in fold_scores[0]
        }

        result = {
            "model_type": model_type,
            "model": last_model,
            "scores": avg_scores,
            "cv_splits": n_cv_splits,
            "fold_scores": fold_scores,
        }
        all_results.append(result)
        logger.info(
            "Model %s: log_loss=%.4f, brier=%.4f, accuracy=%.4f",
            model_type,
            avg_scores["log_loss"],
            avg_scores["brier_score"],
            avg_scores["accuracy"],
        )

    if not all_results:
        return {"model_type": "none", "scores": {}, "cv_splits": n_cv_splits, "all_results": []}

    # Select best by log loss (lower = better)
    best = min(all_results, key=lambda r: r["scores"]["log_loss"])
    best["all_results"] = all_results

    logger.info("Best model: %s (log_loss=%.4f)", best["model_type"], best["scores"]["log_loss"])
    return best


async def _async_train_model(symbol: str, lookback_days: int) -> dict:
    """Train model using the advanced TrainingPipeline.

    Uses EnhancedFeatureEngineer (42 features), TripleBarrierLabeler,
    PurgedTimeSeriesCV, multi-model registry, and publishes via
    ModelPublisher (compatible with ModelServer champion/challenger).

    CRITICAL: Passes async redis client to pipeline.run() so models are
    published to Redis DB 4 and drift references are seeded. Without this,
    models train but the engine never sees them.
    """
    import redis.asyncio as aioredis

    from ..config import WorkerConfig
    from ..ml.training_pipeline import TrainingConfig, TrainingPipeline

    config = WorkerConfig()
    # asyncpg requires postgresql:// scheme, not postgresql+asyncpg://
    db_url = config.database_url.replace("postgresql+asyncpg://", "postgresql://")

    pipeline = TrainingPipeline()
    training_config = TrainingConfig(
        symbol=symbol,
        lookback_days=lookback_days,
    )
    redis_client = aioredis.from_url(strip_redis_db(config.redis_url), db=4, decode_responses=False)
    try:
        result = await pipeline.run(training_config, db_url=db_url, redis=redis_client)
    finally:
        await redis_client.aclose()

    return {
        "symbol": result.symbol,
        "status": "published" if result.best_model_type != "none" else "skipped",
        "model_type": result.best_model_type,
        "cv_log_loss": result.cv_log_loss,
        "cv_accuracy": result.cv_accuracy,
        "train_samples": result.train_samples,
        "version": result.model_version,
    }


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


# ---------------------------------------------------------------------------
# GP Strategy Evolution
# ---------------------------------------------------------------------------


async def _async_evolve_strategy(
    lookback_days: int,
    population_size: int,
    n_generations: int,
) -> dict:
    """Evolve trading rules via genetic programming.

    Fetches OHLCV + computes indicators from DB, runs GPEvolver, returns
    summary of best evolved rules.
    """
    import asyncpg

    from ..config import WorkerConfig
    from ..ml.gp_evolver import GPConfig, GPEvolver

    config = WorkerConfig()
    db_url = config.database_url.replace("postgresql+asyncpg://", "postgresql://")

    conn = await asyncpg.connect(db_url)
    try:
        # Fetch OHLCV daily data for indicator computation
        rows = await conn.fetch(
            """
            SELECT ts, symbol, open, high, low, close, volume
            FROM market_data.ohlcv_daily
            WHERE ts >= NOW() - ($1 || ' days')::interval
            ORDER BY ts ASC
            """,
            str(lookback_days),
        )

        if not rows:
            logger.warning("No OHLCV data found for GP evolution")
            return {"status": "skipped", "reason": "no_data", "rules": []}

        # Group by symbol — we evolve on the first symbol with enough data
        from collections import defaultdict

        symbol_data: dict[str, list] = defaultdict(list)
        for row in rows:
            symbol_data[row["symbol"]].append(row)

        # Pick the symbol with most data
        best_symbol = max(symbol_data, key=lambda s: len(symbol_data[s]))
        data = symbol_data[best_symbol]

        if len(data) < 100:
            logger.warning(
                "Only %d bars for %s, need >= 100 for GP", len(data), best_symbol
            )
            return {"status": "skipped", "reason": "insufficient_data", "rules": []}

        # Build indicator matrix from OHLCV
        closes = np.array([float(row["close"]) for row in data])
        highs = np.array([float(row["high"]) for row in data])
        lows = np.array([float(row["low"]) for row in data])
        volumes = np.array([float(row["volume"]) for row in data])

        # Compute simple indicators as GP terminals
        indicators, indicator_names = _compute_gp_indicators(
            closes, highs, lows, volumes
        )

        if indicators.shape[0] < 100:
            return {"status": "skipped", "reason": "insufficient_computed", "rules": []}

        gp_config = GPConfig(
            population_size=population_size,
            n_generations=n_generations,
        )
        evolver = GPEvolver(config=gp_config)
        rules = evolver.evolve(indicators, closes[-indicators.shape[0]:], indicator_names)

        rule_summaries = [
            {
                "tree_str": r.tree_str,
                "fitness_sharpe": r.fitness_sharpe,
                "n_trades": r.n_trades,
                "win_rate": r.win_rate,
            }
            for r in rules
        ]

        return {
            "status": "evolved",
            "symbol": best_symbol,
            "n_bars": len(data),
            "n_rules": len(rules),
            "rules": rule_summaries,
        }
    finally:
        await conn.close()


def _compute_gp_indicators(
    closes: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    volumes: np.ndarray,
) -> tuple[np.ndarray, list[str]]:
    """Compute simple technical indicators as GP terminals.

    Returns (indicators_matrix, indicator_names) with rows trimmed to valid bars.
    """
    n = len(closes)
    warmup = 30  # bars needed for all indicators

    if n <= warmup:
        return np.empty((0, 0)), []

    indicator_names = [
        "rsi_14", "sma_20_ratio", "ema_9_ratio", "ema_21_ratio",
        "bb_position", "atr_pct", "volume_ratio", "momentum_10",
        "close_change", "high_low_range",
    ]
    n_valid = n - warmup
    matrix = np.zeros((n_valid, len(indicator_names)))

    for i in range(warmup, n):
        idx = i - warmup

        # RSI (simplified Wilder's)
        gains = []
        losses = []
        for j in range(i - 14, i):
            delta = closes[j] - closes[j - 1]
            if delta > 0:
                gains.append(delta)
                losses.append(0.0)
            else:
                gains.append(0.0)
                losses.append(-delta)
        avg_gain = np.mean(gains) if gains else 0.0
        avg_loss = np.mean(losses) if losses else 0.0
        rs = avg_gain / avg_loss if avg_loss > 1e-10 else 100.0
        rsi = 100.0 - (100.0 / (1.0 + rs))
        matrix[idx, 0] = rsi

        # SMA 20 ratio
        sma_20 = np.mean(closes[i - 20 : i])
        matrix[idx, 1] = closes[i] / sma_20 if sma_20 > 0 else 1.0

        # EMA 9 ratio (approx)
        ema_9 = np.mean(closes[i - 9 : i])
        matrix[idx, 2] = closes[i] / ema_9 if ema_9 > 0 else 1.0

        # EMA 21 ratio (approx)
        ema_21 = np.mean(closes[i - 21 : i])
        matrix[idx, 3] = closes[i] / ema_21 if ema_21 > 0 else 1.0

        # BB position (where price sits in Bollinger Band)
        bb_mid = sma_20
        bb_std = np.std(closes[i - 20 : i])
        bb_upper = bb_mid + 2 * bb_std
        bb_lower = bb_mid - 2 * bb_std
        bb_width = bb_upper - bb_lower
        matrix[idx, 4] = (closes[i] - bb_lower) / bb_width if bb_width > 1e-10 else 0.5

        # ATR % (14-period)
        tr_vals = []
        for j in range(i - 14, i):
            tr = max(
                highs[j] - lows[j],
                abs(highs[j] - closes[j - 1]),
                abs(lows[j] - closes[j - 1]),
            )
            tr_vals.append(tr)
        atr = np.mean(tr_vals)
        matrix[idx, 5] = atr / closes[i] if closes[i] > 0 else 0.0

        # Volume ratio (vs 20-day avg)
        vol_avg = np.mean(volumes[i - 20 : i])
        matrix[idx, 6] = volumes[i] / vol_avg if vol_avg > 0 else 1.0

        # Momentum (10-day return)
        matrix[idx, 7] = (closes[i] - closes[i - 10]) / closes[i - 10] if closes[i - 10] > 0 else 0.0

        # 1-day close change
        matrix[idx, 8] = (closes[i] - closes[i - 1]) / closes[i - 1] if closes[i - 1] > 0 else 0.0

        # High-low range %
        matrix[idx, 9] = (highs[i] - lows[i]) / closes[i] if closes[i] > 0 else 0.0

    return matrix, indicator_names


@app.task(name="ml.evolve-strategy", bind=True, max_retries=1, default_retry_delay=600)
def evolve_strategy(
    self,
    lookback_days: int = 180,
    population_size: int = 500,
    n_generations: int = 20,
) -> dict:
    """Evolve new trading rules via genetic programming.

    Fetches OHLCV data from DB, computes indicators, runs GP evolution,
    and returns best evolved rules.

    Args:
        lookback_days: Days of historical data for evolution.
        population_size: GP population size.
        n_generations: Number of GP generations.

    Returns:
        Summary dict with evolved rules.
    """
    logger.info(
        "GP evolution task: lookback=%d, pop=%d, gen=%d",
        lookback_days,
        population_size,
        n_generations,
    )
    try:
        result = asyncio.run(
            _async_evolve_strategy(lookback_days, population_size, n_generations)
        )
        logger.info(
            "GP evolution result: status=%s, rules=%d",
            result.get("status"),
            result.get("n_rules", 0),
        )
        return result
    except Exception as exc:
        logger.exception("GP evolution failed")
        raise self.retry(exc=exc)

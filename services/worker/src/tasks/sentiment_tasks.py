"""Sentiment analysis Celery tasks.

Orchestrates: news collection -> symbol extraction -> dual scoring -> Redis cache.

Uses DualSentimentScorer (VADER + FinBERT) by default, falls back to
FinBERT-only SentimentScorer if DualSentimentScorer fails to initialize.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import Any

import orjson
import redis.asyncio as aioredis

from ..celery_app import app
from ..config import WorkerConfig

logger = logging.getLogger(__name__)


def _create_scorer() -> tuple[Any, bool]:
    """Create the best available sentiment scorer.

    Returns:
        (scorer, is_dual) — the scorer instance and whether it's a DualSentimentScorer.
    """
    from ..ml.sentiment_scorer import DualSentimentScorer, SentimentScorer

    try:
        dual = DualSentimentScorer()
        if dual.vader_available or dual.finbert_available:
            logger.info(
                "Using dual VADER+FinBERT scorer (vader=%s, finbert=%s)",
                dual.vader_available,
                dual.finbert_available,
            )
            return dual, True
    except Exception:
        logger.debug("DualSentimentScorer init failed, trying FinBERT-only")

    logger.info("Falling back to FinBERT-only scorer")
    return SentimentScorer(), False


async def _collect_and_score() -> dict[str, Any]:
    """Full sentiment pipeline: collect -> extract symbols -> score."""
    from ..ml.news_collector import NewsCollector
    from ..ml.sentiment_scorer import aggregate_sentiment_scores
    from ..ml.symbol_extractor import extract_symbols

    collector = NewsCollector()
    articles = collector.collect(max_articles=30)

    if not articles:
        return {"status": "no_articles", "symbols_scored": 0}

    # Extract symbols from each article
    for article in articles:
        text = f"{article['title']} {article.get('text', '')}"
        article["symbols"] = extract_symbols(text)

    texts = [f"{a['title']}. {a.get('text', '')[:200]}" for a in articles]
    scorer, is_dual = _create_scorer()

    # Score articles — DualSentimentScorer returns float[], SentimentScorer
    # returns (label, confidence)[] requiring to_numeric() conversion.
    numeric_scores: list[float]
    if is_dual:
        try:
            numeric_scores = scorer.score_batch(texts)
        except Exception:
            logger.warning("Dual scoring failed, using neutral fallback")
            numeric_scores = [0.0] * len(articles)
    else:
        try:
            label_scores = scorer.score_batch(texts)
            numeric_scores = [
                scorer.to_numeric(label, conf) for label, conf in label_scores
            ]
        except Exception:
            logger.warning("FinBERT scoring unavailable, using neutral fallback")
            numeric_scores = [0.0] * len(articles)

    # Aggregate per symbol
    symbol_scores: dict[str, list[dict[str, Any]]] = {}
    for article, score_val in zip(articles, numeric_scores):
        for sym in article.get("symbols", []):
            if sym not in symbol_scores:
                symbol_scores[sym] = []
            symbol_scores[sym].append({
                "score": score_val,
                "confidence": abs(score_val),
                "recency_weight": 1.0,
            })

    aggregated = {}
    for sym, scores_list in symbol_scores.items():
        aggregated[sym] = aggregate_sentiment_scores(scores_list)

    return {
        "status": "scored",
        "article_count": len(articles),
        "symbols_scored": len(aggregated),
        "scores": aggregated,
    }


async def _cache_sentiment(result: dict[str, Any]) -> None:
    """Cache sentiment scores to Redis DB 3 with 2h TTL."""
    redis_url = WorkerConfig().redis_url
    # Strip DB suffix — we always use /3 for sentiment cache
    redis_url = redis_url.rsplit("/", 1)[0] if "/" in redis_url.split("//", 1)[-1] else redis_url
    r = aioredis.from_url(f"{redis_url}/3")
    try:
        scores = result.get("scores", {})
        for sym, score_data in scores.items():
            key = f"sentiment:{sym}"
            await r.set(key, orjson.dumps(score_data), ex=7200)  # 2h TTL

        # Also cache summary
        summary_key = f"sentiment:summary:{date.today().isoformat()}"
        await r.set(summary_key, orjson.dumps({
            "article_count": result.get("article_count", 0),
            "symbols_scored": result.get("symbols_scored", 0),
        }), ex=86400)
    finally:
        await r.aclose()


async def _run_sentiment_pipeline() -> dict[str, Any]:
    """Orchestrate sentiment pipeline in single event loop."""
    result = await _collect_and_score()
    if result.get("status") == "scored":
        await _cache_sentiment(result)
    return result


@app.task(name="tasks.sentiment_tasks.score_news_sentiment")
def score_news_sentiment() -> dict[str, Any]:
    """Celery task: collect and score financial news sentiment."""
    result = asyncio.run(_run_sentiment_pipeline())
    logger.info(
        "Sentiment: %d articles, %d symbols scored",
        result.get("article_count", 0),
        result.get("symbols_scored", 0),
    )
    return result

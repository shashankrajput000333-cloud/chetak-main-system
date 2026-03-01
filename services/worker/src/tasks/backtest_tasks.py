"""Auto self-backtesting -- nightly strategy health check.

Runs 90-day backtests for all active strategies at 17:00 IST (after
market close + historical data download). Stores rankings in Redis DB 3.
Detects degradation (Sharpe drop >20%, max DD increase >50%) and alerts
via Telegram.

QCLAW Q-Worker layer.
"""
from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import orjson

from ..celery_app import app

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")

__all__ = ["auto_backtest"]


@dataclass(frozen=True, slots=True)
class BacktestRanking:
    """Ranking record for a single strategy backtest run."""

    strategy_id: str
    strategy_type: str
    sharpe_ratio: float
    max_drawdown: float
    total_pnl: float
    total_trades: int
    win_rate: float
    run_date: str  # ISO format
    lookback_days: int


async def _store_ranking(ranking: BacktestRanking, redis_url: str = "") -> None:
    """Store ranking in Redis DB 3 with 30-day TTL."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        logger.warning("redis[asyncio] not installed -- skipping ranking storage")
        return

    url = redis_url or os.getenv("REDIS_URL", "redis://pulse:6379")
    client = aioredis.from_url(f"{url}/3", decode_responses=False)
    try:
        key = f"backtest:ranking:{ranking.strategy_id}:{ranking.run_date}"
        data = orjson.dumps(asdict(ranking))
        await client.set(key, data, ex=86400 * 30)  # 30-day TTL

        # Update latest ranking index
        index_key = f"backtest:ranking:latest:{ranking.strategy_id}"
        await client.set(index_key, data, ex=86400 * 30)
    finally:
        await client.aclose()


async def _get_previous_ranking(
    strategy_id: str,
    redis_url: str = "",
) -> BacktestRanking | None:
    """Fetch previous ranking for degradation comparison."""
    try:
        import redis.asyncio as aioredis
    except ImportError:
        return None

    url = redis_url or os.getenv("REDIS_URL", "redis://pulse:6379")
    client = aioredis.from_url(f"{url}/3", decode_responses=False)
    try:
        key = f"backtest:ranking:latest:{strategy_id}"
        data = await client.get(key)
        if data:
            d = orjson.loads(data)
            return BacktestRanking(**d)
        return None
    except Exception:
        return None
    finally:
        await client.aclose()


async def _check_degradation(
    current: BacktestRanking,
    previous: BacktestRanking | None,
) -> list[str]:
    """Compare current vs previous ranking. Returns list of alert messages."""
    if previous is None:
        return []

    alerts: list[str] = []

    # Sharpe ratio degradation > 20%
    if previous.sharpe_ratio > 0 and current.sharpe_ratio > 0:
        sharpe_drop = (
            (previous.sharpe_ratio - current.sharpe_ratio) / previous.sharpe_ratio
        )
        if sharpe_drop > 0.20:
            alerts.append(
                f"Sharpe degradation: {current.strategy_id} "
                f"({previous.sharpe_ratio:.2f} -> {current.sharpe_ratio:.2f}, "
                f"-{sharpe_drop:.0%})"
            )

    # Max drawdown increase > 50%
    if previous.max_drawdown > 0:
        dd_increase = (
            (current.max_drawdown - previous.max_drawdown) / previous.max_drawdown
        )
        if dd_increase > 0.50:
            alerts.append(
                f"Drawdown increase: {current.strategy_id} "
                f"({previous.max_drawdown:.2%} -> {current.max_drawdown:.2%}, "
                f"+{dd_increase:.0%})"
            )

    return alerts


async def _run_auto_backtest_async(
    dsn: str,
    lookback_days: int = 90,
    redis_url: str = "",
) -> dict:
    """Core async logic for auto-backtesting all active strategies."""
    import asyncpg
    from simulation.src.backtesting.engine import BacktestConfig, BacktestEngine

    now = datetime.now(tz=IST)
    end_date = now.strftime("%Y-%m-%d")
    start_date = (now - timedelta(days=lookback_days)).strftime("%Y-%m-%d")

    result: dict = {"strategies_tested": 0, "errors": 0, "alerts": []}

    pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=3)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT strategy_id, strategy_type, parameters "
                "FROM strategies WHERE is_active = true"
            )

        engine = BacktestEngine(dsn=dsn)

        for row in rows:
            strategy_id = row["strategy_id"]
            strategy_type = row["strategy_type"]
            params = orjson.loads(row["parameters"]) if row["parameters"] else {}
            symbols = params.pop("symbols", [])

            if not symbols:
                logger.info("Skipping %s -- no symbols configured", strategy_id)
                continue

            try:
                config = BacktestConfig(
                    strategy_name=strategy_type,
                    strategy_params=params,
                    symbols=symbols,
                    start_date=start_date,
                    end_date=end_date,
                )
                bt_result = await engine.run(config)

                ranking = BacktestRanking(
                    strategy_id=strategy_id,
                    strategy_type=strategy_type,
                    sharpe_ratio=bt_result.sharpe_ratio,
                    max_drawdown=bt_result.max_drawdown,
                    total_pnl=bt_result.total_pnl,
                    total_trades=bt_result.total_trades,
                    win_rate=bt_result.win_rate,
                    run_date=end_date,
                    lookback_days=lookback_days,
                )

                # Get previous for degradation check
                previous = await _get_previous_ranking(strategy_id, redis_url)

                # Store current
                await _store_ranking(ranking, redis_url)

                # Check degradation
                alerts = await _check_degradation(ranking, previous)
                result["alerts"].extend(alerts)

                result["strategies_tested"] += 1
                logger.info(
                    "Auto-backtest %s: Sharpe=%.2f DD=%.2f%% PnL=%.0f",
                    strategy_id,
                    ranking.sharpe_ratio,
                    ranking.max_drawdown * 100,
                    ranking.total_pnl,
                )

            except Exception:
                result["errors"] += 1
                logger.exception("Auto-backtest failed for %s", strategy_id)

    finally:
        await pool.close()

    # Send alerts via Telegram
    if result["alerts"]:
        for alert in result["alerts"]:
            logger.warning("DEGRADATION ALERT: %s", alert)
            try:
                app.send_task(
                    "worker.send_telegram",
                    kwargs={"message": f"Strategy Degradation\n{alert}"},
                    queue="notifications",
                )
            except Exception:
                logger.exception("Failed to send degradation alert")

    return result


@app.task(name="worker.auto_backtest", bind=True, max_retries=1)
def auto_backtest(self, lookback_days: int = 90) -> dict:
    """Celery task: run auto-backtest for all active strategies.

    Scheduled via Beat at 17:00 IST (after historical data download at 16:30).
    """
    # Skip on weekends
    now = datetime.now(tz=IST)
    if now.weekday() >= 5:  # Sat/Sun
        logger.info("Auto-backtest skipped: weekend")
        return {"skipped": "weekend"}

    dsn = os.getenv(
        "DATABASE_URL",
        "postgresql://chetak:change-me-local@vault:5432/trading_db",
    )
    redis_url = os.getenv("REDIS_URL", "redis://pulse:6379")

    return asyncio.run(_run_auto_backtest_async(dsn, lookback_days, redis_url))

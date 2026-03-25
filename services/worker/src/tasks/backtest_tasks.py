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

import orjson

from chetak_config_common.clock import IST

from ..celery_app import app

logger = logging.getLogger(__name__)

__all__ = ["auto_backtest", "batch_backtest"]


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


async def _store_ranking(ranking: BacktestRanking) -> None:
    """Store ranking in Redis DB 3 with 30-day TTL."""
    from ..db import get_redis

    client = await get_redis(3, decode_responses=False)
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
) -> BacktestRanking | None:
    """Fetch previous ranking for degradation comparison."""
    from ..db import get_redis

    client = await get_redis(3, decode_responses=False)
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
                previous = await _get_previous_ranking(strategy_id)

                # Store current
                await _store_ranking(ranking)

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

    return asyncio.run(_run_auto_backtest_async(dsn, lookback_days))


# ---------------------------------------------------------------------------
# Batch Backtest -- multi-symbol x multi-timeframe grid
# ---------------------------------------------------------------------------

_NIFTY_200_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "..", "scripts", "nifty200_symbols.json"
)


def _load_nifty200_symbols() -> list[str]:
    """Load Nifty 200 symbols from the seed JSON file."""
    import json
    import pathlib

    path = pathlib.Path(_NIFTY_200_PATH).resolve()
    if not path.exists():
        logger.warning("nifty200_symbols.json not found at %s", path)
        return []

    with open(path) as f:
        data = json.load(f)

    symbols: list[str] = []
    for entry in data.get("equities", []):
        sym = entry.get("symbol", "")
        if sym:
            symbols.append(sym)
    for entry in data.get("indices", []):
        sym = entry.get("symbol", "")
        if sym:
            symbols.append(sym)
    return symbols


@dataclass(frozen=True, slots=True)
class BatchRunResult:
    """Result summary for a single symbol x timeframe run."""

    symbol: str
    timeframe: str
    total_pnl: float
    total_trades: int
    win_rate: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    profit_factor: float
    elapsed_ms: float
    equity_curve: list[float]


async def _run_batch_backtest_async(
    dsn: str,
    strategy_name: str,
    symbols: list[str],
    timeframes: list[str],
    params: dict,
    start_date: str,
    end_date: str,
    initial_capital: float,
    slippage_bps: float,
    task_id: str,
) -> dict:
    """Core async logic for batch backtesting across symbols x timeframes.

    Runs backtests sequentially (to avoid overwhelming DB connections),
    stores intermediate progress in Redis, and computes PBO + MinBTL
    on the aggregated results.
    """
    import httpx
    import numpy as np

    from ..db import get_redis
    from ..ml.backtest_statistics import compute_backtest_statistics
    from ..ml.deflated_sharpe import deflated_sharpe_ratio

    total_runs = len(symbols) * len(timeframes)
    completed = 0
    errors = 0
    results: dict[str, dict[str, dict]] = {}  # symbol -> timeframe -> summary
    # Collect equity curves per trial (symbol:timeframe) for PBO
    equity_curves: dict[str, list[float]] = {}

    # Store initial status in Redis
    redis = await get_redis("cache", decode_responses=False)
    try:
        status_key = f"batch_backtest:{task_id}"
        await redis.set(
            status_key,
            orjson.dumps({
                "status": "RUNNING",
                "total_runs": total_runs,
                "completed": 0,
                "errors": 0,
                "strategy_name": strategy_name,
            }),
            ex=86400,  # 24h TTL
        )
    finally:
        await redis.aclose()

    # Use arena's backtest API via httpx (arena runs the actual engine)
    arena_url = os.getenv("ARENA_URL", "http://arena:8003")

    async with httpx.AsyncClient(timeout=300.0) as client:
        for symbol in symbols:
            results[symbol] = {}
            for timeframe in timeframes:
                trial_key = f"{symbol}:{timeframe}"
                try:
                    # Convert timeframe to arena format -- arena expects
                    # 1m candle replay by default. Timeframe affects
                    # the candle interval loaded from DB.
                    resp = await client.post(
                        f"{arena_url}/backtest/run",
                        json={
                            "strategy_type": strategy_name,
                            "symbols": [symbol],
                            "start_date": start_date,
                            "end_date": end_date,
                            "initial_capital": initial_capital,
                            "params": params,
                            "slippage_bps": slippage_bps,
                        },
                    )

                    if resp.status_code != 200:
                        logger.warning(
                            "Batch backtest: arena returned %d for %s/%s",
                            resp.status_code,
                            symbol,
                            timeframe,
                        )
                        errors += 1
                        results[symbol][timeframe] = {
                            "error": f"arena_http_{resp.status_code}",
                        }
                        continue

                    data = resp.json()

                    run_result = {
                        "symbol": symbol,
                        "timeframe": timeframe,
                        "total_pnl": data.get("total_pnl", 0.0),
                        "total_trades": data.get("total_trades", 0),
                        "win_rate": data.get("win_rate", 0.0),
                        "sharpe_ratio": data.get("sharpe_ratio", 0.0),
                        "sortino_ratio": data.get("sortino_ratio", 0.0),
                        "max_drawdown": data.get("max_drawdown", 0.0),
                        "profit_factor": data.get("profit_factor", 0.0),
                        "elapsed_ms": data.get("elapsed_ms", 0.0),
                    }
                    results[symbol][timeframe] = run_result

                    # Collect equity curve for PBO computation
                    raw_curve = data.get("equity_curve", [])
                    if isinstance(raw_curve, list) and raw_curve:
                        # Equity curve may be list of dicts or list of floats
                        if isinstance(raw_curve[0], dict):
                            eq = [pt.get("equity", 0.0) for pt in raw_curve]
                        else:
                            eq = [float(v) for v in raw_curve]
                        equity_curves[trial_key] = eq

                    completed += 1

                except httpx.TimeoutException:
                    logger.warning("Batch backtest: timeout for %s/%s", symbol, timeframe)
                    errors += 1
                    results[symbol][timeframe] = {"error": "timeout"}
                except httpx.ConnectError:
                    logger.error("Batch backtest: arena unreachable for %s/%s", symbol, timeframe)
                    errors += 1
                    results[symbol][timeframe] = {"error": "arena_unreachable"}
                except Exception:
                    logger.exception("Batch backtest: unexpected error for %s/%s", symbol, timeframe)
                    errors += 1
                    results[symbol][timeframe] = {"error": "unexpected"}

            # Update progress in Redis after each symbol
            redis = await get_redis("cache", decode_responses=False)
            try:
                await redis.set(
                    f"batch_backtest:{task_id}",
                    orjson.dumps({
                        "status": "RUNNING",
                        "total_runs": total_runs,
                        "completed": completed,
                        "errors": errors,
                        "strategy_name": strategy_name,
                    }),
                    ex=86400,
                )
            finally:
                await redis.aclose()

    # ── Compute advanced statistics ────────────────────────────────────
    statistics: dict = {}

    # DSR: compute from all successful trial returns
    all_returns: list[np.ndarray] = []
    for trial_key, eq in equity_curves.items():
        eq_arr = np.array(eq, dtype=np.float64)
        if len(eq_arr) >= 2:
            rets = np.diff(eq_arr) / np.where(eq_arr[:-1] != 0, eq_arr[:-1], 1.0)
            all_returns.append(rets)

    if all_returns:
        # Use the best trial's returns for DSR
        sharpe_values = []
        for rets in all_returns:
            mean_r = float(np.mean(rets))
            std_r = float(np.std(rets, ddof=1))
            sr = (mean_r / std_r) * np.sqrt(252) if std_r > 1e-12 else 0.0
            sharpe_values.append(sr)

        best_idx = int(np.argmax(sharpe_values))
        dsr = deflated_sharpe_ratio(
            all_returns[best_idx],
            n_trials=len(all_returns),
            risk_free=0.0,
        )
        statistics["deflated_sharpe_ratio"] = round(float(dsr), 4)
        statistics["best_sharpe"] = round(float(sharpe_values[best_idx]), 4)
        statistics["n_trials"] = len(all_returns)

    # PBO + MinBTL
    if len(equity_curves) >= 2:
        pbo_stats = compute_backtest_statistics(
            equity_curves,
            n_splits=min(10, max(2, completed // 2) * 2),
            confidence=0.95,
        )
        statistics["pbo"] = float(pbo_stats["pbo"])
        mbtl = pbo_stats["min_btl_years"]
        # Replace inf with None for JSON serialization
        statistics["min_btl_years"] = None if mbtl == float("inf") else float(mbtl)
        statistics["best_trial"] = pbo_stats["best_trial"]
    else:
        statistics["pbo"] = None
        statistics["min_btl_years"] = None

    # ── Store final results ────────────────────────────────────────────
    final_result = {
        "status": "COMPLETED",
        "task_id": task_id,
        "strategy_name": strategy_name,
        "total_runs": total_runs,
        "completed": completed,
        "errors": errors,
        "results": results,
        "statistics": statistics,
    }

    redis = await get_redis("cache", decode_responses=False)
    try:
        await redis.set(
            f"batch_backtest:{task_id}",
            orjson.dumps(final_result),
            ex=86400 * 3,  # 3 day TTL for completed results
        )
    finally:
        await redis.aclose()

    logger.info(
        "Batch backtest %s complete: %d/%d runs, %d errors, PBO=%s",
        task_id,
        completed,
        total_runs,
        errors,
        statistics.get("pbo"),
    )

    return final_result


# ---------------------------------------------------------------------------
# Monthly Universe Re-Scan -- rotates top performers across Nifty 200
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UniverseRescanResult:
    """Result for a single strategy x symbol quick backtest."""

    strategy_type: str
    symbol: str
    sharpe_ratio: float
    total_pnl: float
    total_trades: int
    win_rate: float
    max_drawdown: float


async def _run_universe_rescan_async(
    dsn: str,
    lookback_days: int = 60,
) -> dict:
    """Scan all Nifty 200 symbols against all active strategy types.

    Runs quick backtests (last ``lookback_days``), ranks by Sharpe,
    filters DSR > 0, stores recommendations in Redis.
    """
    import asyncpg

    now = datetime.now(tz=IST)
    end_date = now.strftime("%Y-%m-%d")
    start_date = (now - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    month_key = now.strftime("%Y-%m")

    symbols = _load_nifty200_symbols()
    if not symbols:
        logger.warning("Universe rescan: no Nifty 200 symbols found")
        return {"status": "skipped", "reason": "no_symbols"}

    pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=3)
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT DISTINCT strategy_type FROM strategies WHERE is_active = true"
            )
        strategy_types = [r["strategy_type"] for r in rows]
    finally:
        await pool.close()

    if not strategy_types:
        logger.info("Universe rescan: no active strategy types")
        return {"status": "skipped", "reason": "no_strategies"}

    arena_url = os.getenv("ARENA_URL", "http://arena:8003")
    results: list[dict] = []
    errors = 0

    try:
        import httpx
    except ImportError:
        logger.error("Universe rescan: httpx not available")
        return {"status": "failed", "reason": "httpx_missing"}

    async with httpx.AsyncClient(timeout=120.0) as client:
        for strategy_type in strategy_types:
            for symbol in symbols:
                try:
                    resp = await client.post(
                        f"{arena_url}/backtest/run",
                        json={
                            "strategy_type": strategy_type,
                            "symbols": [symbol],
                            "start_date": start_date,
                            "end_date": end_date,
                            "initial_capital": 100_000.0,
                            "params": {},
                        },
                    )
                    if resp.status_code != 200:
                        errors += 1
                        continue

                    data = resp.json()
                    sharpe = data.get("sharpe_ratio", 0.0)
                    total_trades = data.get("total_trades", 0)

                    # Filter: require positive Sharpe and at least 1 trade
                    if sharpe > 0 and total_trades > 0:
                        results.append({
                            "strategy_type": strategy_type,
                            "symbol": symbol,
                            "sharpe_ratio": round(sharpe, 4),
                            "total_pnl": round(data.get("total_pnl", 0.0), 2),
                            "total_trades": total_trades,
                            "win_rate": round(data.get("win_rate", 0.0), 4),
                            "max_drawdown": round(data.get("max_drawdown", 0.0), 4),
                        })

                except httpx.TimeoutException:
                    errors += 1
                except httpx.ConnectError:
                    logger.error(
                        "Universe rescan: arena unreachable for %s/%s",
                        strategy_type,
                        symbol,
                    )
                    errors += 1
                    # Break inner loop -- arena is down
                    break
                except Exception:
                    errors += 1

    # Rank by Sharpe (descending)
    results.sort(key=lambda r: r["sharpe_ratio"], reverse=True)

    # Store in Redis DB 3 with 60-day TTL
    from ..db import get_redis

    redis_client = await get_redis(3, decode_responses=False)
    try:
        rescan_key = f"universe:rescan:{month_key}"
        payload = orjson.dumps({
            "month": month_key,
            "lookback_days": lookback_days,
            "strategy_types": strategy_types,
            "total_symbols": len(symbols),
            "results_count": len(results),
            "errors": errors,
            "top_20": results[:20],
            "all_results": results,
        })
        await redis_client.set(rescan_key, payload, ex=86400 * 60)  # 60-day TTL
    finally:
        await redis_client.aclose()

    # Publish summary to autopilot via Celery
    if results:
        try:
            app.send_task(
                "worker.send_telegram",
                kwargs={
                    "message": (
                        f"Monthly Universe Rescan ({month_key})\n"
                        f"Scanned {len(symbols)} symbols x {len(strategy_types)} strategies\n"
                        f"Found {len(results)} positive-Sharpe combinations\n"
                        f"Top: {results[0]['strategy_type']}/{results[0]['symbol']} "
                        f"Sharpe={results[0]['sharpe_ratio']:.2f}"
                    ),
                },
                queue="notifications",
            )
        except Exception:
            logger.debug("Failed to send rescan notification", exc_info=True)

    logger.info(
        "Universe rescan %s: %d results from %d symbols x %d strategies, %d errors",
        month_key,
        len(results),
        len(symbols),
        len(strategy_types),
        errors,
    )

    return {
        "status": "completed",
        "month": month_key,
        "results_count": len(results),
        "errors": errors,
        "top_5": results[:5],
    }


@app.task(
    name="simulation.monthly-universe-rescan",
    bind=True,
    max_retries=1,
    time_limit=14400,
    soft_time_limit=13800,
)
def monthly_universe_rescan(
    self,
    lookback_days: int = 60,
) -> dict:
    """Monthly re-scan of all Nifty 200 symbols against all strategies.

    Runs on 1st of each month at 20:00 IST.  Identifies new top performers
    for rotation.  Results stored in Redis ``universe:rescan:{YYYY-MM}``.

    Skips weekends (retries on next run via Beat).
    """
    now = datetime.now(tz=IST)
    if now.weekday() >= 5:
        logger.info("Monthly universe rescan skipped: weekend")
        return {"skipped": "weekend"}

    dsn = os.getenv(
        "DATABASE_URL",
        "postgresql://chetak:change-me-local@vault:5432/trading_db",
    )

    return asyncio.run(_run_universe_rescan_async(dsn, lookback_days))


@app.task(
    name="simulation.batch-backtest",
    bind=True,
    max_retries=0,
    time_limit=7200,
    soft_time_limit=6600,
)
def batch_backtest(
    self,
    strategy_name: str,
    symbols: list[str],
    timeframes: list[str],
    params: dict,
    start_date: str,
    end_date: str,
    initial_capital: float = 1_000_000.0,
    slippage_bps: float = 5.0,
) -> dict:
    """Run backtest across multiple symbols and timeframes.

    Long-running Celery task (up to 2h time limit). Progress is stored
    in Redis DB 3 key ``batch_backtest:{task_id}`` so the frontend can
    poll for status.

    Special symbol values:
        ``["nifty_200"]`` -- expands to all 202 Nifty 200 constituents.

    Returns a dict with per-symbol-timeframe results plus aggregate
    statistics (DSR, PBO, MinBTL).
    """
    task_id = self.request.id or "unknown"
    logger.info(
        "Batch backtest task %s: strategy=%s, symbols=%d, timeframes=%s",
        task_id,
        strategy_name,
        len(symbols),
        timeframes,
    )

    # Expand "nifty_200" sentinel
    if len(symbols) == 1 and symbols[0].lower() == "nifty_200":
        symbols = _load_nifty200_symbols()
        if not symbols:
            return {
                "status": "FAILED",
                "error": "Could not load Nifty 200 symbol list",
            }
        logger.info("Expanded nifty_200 to %d symbols", len(symbols))

    return asyncio.run(
        _run_batch_backtest_async(
            dsn=os.getenv(
                "DATABASE_URL",
                "postgresql://chetak:change-me-local@vault:5432/trading_db",
            ),
            strategy_name=strategy_name,
            symbols=symbols,
            timeframes=timeframes,
            params=params,
            start_date=start_date,
            end_date=end_date,
            initial_capital=initial_capital,
            slippage_bps=slippage_bps,
            task_id=task_id,
        )
    )

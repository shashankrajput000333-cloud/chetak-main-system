"""Simulation tasks -- walk-forward optimization via Celery.

Delegates to the Simulation service's WalkForwardOptimizer and stores
results in the walk_forward_results table.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import asyncpg

from ..celery_app import app
from ..config import WorkerConfig

logger = logging.getLogger(__name__)


async def _async_run_walk_forward(
    result_uid: str,
    strategy_name: str,
    symbols: list[str],
    start_date: str,
    end_date: str,
    param_grid: dict[str, list],
    n_windows: int,
    train_pct: float,
    initial_capital: float,
) -> dict[str, Any]:
    """Run walk-forward optimization and persist results."""
    from simulation.src.backtesting.walk_forward import WalkForwardOptimizer

    config = WorkerConfig()
    pool = await asyncpg.create_pool(config.database_url, min_size=1, max_size=3)

    try:
        # Mark as running
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO walk_forward_results (result_uid, strategy_name, status, config, created_at)
                VALUES ($1, $2, 'running', $3::jsonb, NOW())
                ON CONFLICT (result_uid) DO UPDATE SET status = 'running'
                """,
                result_uid,
                strategy_name,
                f'{{"symbols": {symbols}, "n_windows": {n_windows}, "train_pct": {train_pct}}}',
            )

        # Run walk-forward
        optimizer = WalkForwardOptimizer()
        result = await optimizer.optimize(
            strategy_name=strategy_name,
            symbols=symbols,
            start_date=start_date,
            end_date=end_date,
            param_grid=param_grid,
            n_windows=n_windows,
            train_pct=train_pct,
            initial_capital=initial_capital,
        )

        # Persist results
        import json
        windows_json = json.dumps(
            [{"window_idx": w.window_idx, "train_sharpe": w.train_sharpe,
              "test_sharpe": w.test_sharpe, "best_params": w.best_params}
             for w in (result.windows if hasattr(result, "windows") else [])]
        )
        agg_metrics = json.dumps(
            result.aggregated_metrics if hasattr(result, "aggregated_metrics") else {}
        )

        async with pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE walk_forward_results
                SET status = 'completed', windows = $2::jsonb,
                    aggregated_metrics = $3::jsonb, completed_at = NOW()
                WHERE result_uid = $1
                """,
                result_uid,
                windows_json,
                agg_metrics,
            )

        logger.info("Walk-forward %s completed", result_uid)
        return {"result_uid": result_uid, "status": "completed"}

    except Exception:
        logger.exception("Walk-forward %s failed", result_uid)
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE walk_forward_results SET status = 'failed' WHERE result_uid = $1",
                result_uid,
            )
        return {"result_uid": result_uid, "status": "failed"}
    finally:
        await pool.close()


@app.task(name="worker.run_walk_forward", bind=True, max_retries=1, default_retry_delay=60)
def run_walk_forward_task(
    self,
    result_uid: str,
    strategy_name: str,
    symbols: list[str],
    start_date: str,
    end_date: str,
    param_grid: dict[str, list],
    n_windows: int = 5,
    train_pct: float = 0.7,
    initial_capital: float = 1_000_000.0,
) -> dict:
    """Celery task: run walk-forward optimization."""
    logger.info("Celery task: walk-forward %s for %s", result_uid, strategy_name)
    try:
        return asyncio.get_event_loop().run_until_complete(
            _async_run_walk_forward(
                result_uid, strategy_name, symbols, start_date, end_date,
                param_grid, n_windows, train_pct, initial_capital,
            )
        )
    except Exception as exc:
        logger.exception("Walk-forward task failed")
        raise self.retry(exc=exc)

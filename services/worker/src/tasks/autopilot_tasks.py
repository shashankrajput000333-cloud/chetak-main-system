"""AutoPilotTask — daily strategy rotation via StrategyAllocator.

Schedule: 17:30 IST daily (after auto_backtest at 17:00)
Flow:
  1. Read Nifty 200 symbols from JSON
  2. Read backtest results from Redis (written by auto_backtest at 17:00)
  3. Read live PerformanceStore data from Redis
  4. Compute allocations via StrategyAllocator
  5. Store snapshot + log to Redis
  6. Apply changed allocations to DB
  7. Publish config:strategy_updated for changed strategies
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

logger = logging.getLogger(__name__)


# ── Lightweight copy of StrategyAllocator types (avoid cross-service import) ──


@dataclass(frozen=True, slots=True)
class StrategyScore:
    strategy_type: str
    symbol: str
    sharpe_20d: float
    sharpe_backtest: float
    pnl_20d: float
    win_rate_20d: float
    consecutive_losses: int
    correlation_penalty: float
    regime_affinity: float


@dataclass(frozen=True, slots=True)
class AllocationDecision:
    strategy_type: str
    symbol: str
    allocation: float
    blended_sharpe: float
    active: bool
    reason: str


_MANUAL_ONLY = frozenset({"pair_trading"})
_BENCHMARK_SYMBOLS = ("NSE:NIFTY50", "NSE:NIFTYBANK")


def _compute_autopilot_allocations(
    *,
    backtest_results: dict[tuple[str, str], dict],
    live_perf: dict[tuple[str, str], dict],
    risk_budget: float,
    min_sharpe: float = 0.3,
    active_ml_symbols: set[str] | None = None,
) -> list[AllocationDecision]:
    """Transform backtest + live data into allocation decisions."""
    scores: list[StrategyScore] = []

    for (strategy_type, symbol), bt in backtest_results.items():
        live = live_perf.get((strategy_type, symbol), {})
        scores.append(StrategyScore(
            strategy_type=strategy_type,
            symbol=symbol,
            sharpe_20d=live.get("sharpe", bt.get("sharpe_ratio", 0.0)),
            sharpe_backtest=bt.get("sharpe_ratio", 0.0),
            pnl_20d=live.get("pnl", 0.0),
            win_rate_20d=live.get("win_rate", bt.get("win_rate", 0.0)),
            consecutive_losses=live.get("consecutive_losses", 0),
            correlation_penalty=live.get("correlation_penalty", 1.0),
            regime_affinity=live.get("regime_affinity", 1.0),
        ))

    return _allocate(
        scores,
        risk_budget=risk_budget,
        min_sharpe=min_sharpe,
        active_ml_symbols=active_ml_symbols,
    )


def _allocate(
    scores: list[StrategyScore],
    *,
    risk_budget: float,
    min_sharpe: float = 0.3,
    max_single_pct: float = 0.30,
    max_type_pct: float = 0.50,
    active_ml_symbols: set[str] | None = None,
) -> list[AllocationDecision]:
    """Pure-function allocator (same algorithm as StrategyAllocator)."""
    if not scores:
        return []

    ml_symbols = active_ml_symbols or set()
    candidates: list[tuple[StrategyScore, float, str]] = []

    for s in scores:
        if s.consecutive_losses >= 3:
            candidates.append((s, 0.0, "emergency_disable"))
            continue
        if s.strategy_type in _MANUAL_ONLY:
            candidates.append((s, 0.0, "manual_only"))
            continue
        if s.strategy_type == "ml_signal" and s.symbol not in ml_symbols:
            candidates.append((s, 0.0, "no_ml_model"))
            continue
        if math.isnan(s.sharpe_20d) or math.isnan(s.sharpe_backtest):
            candidates.append((s, 0.0, "insufficient_data"))
            continue
        blended = 0.6 * s.sharpe_20d + 0.4 * s.sharpe_backtest
        if blended < min_sharpe:
            candidates.append((s, blended, "low_sharpe"))
            continue
        candidates.append((s, blended, "active"))

    active = [(s, b) for s, b, r in candidates if r == "active"]
    inactive = [(s, b, r) for s, b, r in candidates if r != "active"]

    if not active:
        return [
            AllocationDecision(s.strategy_type, s.symbol, 0.0, b, False, r)
            for s, b, r in candidates
        ]

    max_blended = max(b for _, b in active)
    fractions = []
    for s, b in active:
        frac = 0.5 * (b / max_blended) if max_blended > 0 else 0.0
        frac *= s.correlation_penalty
        fractions.append(frac)

    total_frac = sum(fractions) or 1.0
    max_alloc = risk_budget * max_single_pct
    raw_allocs = [risk_budget * f / total_frac for f in fractions]
    capped = [min(a, max_alloc) for a in raw_allocs]

    type_totals: dict[str, float] = {}
    for (s, _), alloc in zip(active, capped, strict=False):
        type_totals[s.strategy_type] = type_totals.get(s.strategy_type, 0) + alloc
    type_cap = risk_budget * max_type_pct
    type_scale = {
        st: min(1.0, type_cap / t) if t > 0 else 1.0
        for st, t in type_totals.items()
    }

    final = [
        a * type_scale.get(s.strategy_type, 1.0) for (s, _), a in zip(active, capped, strict=False)
    ]
    final_total = sum(final) or 1.0
    final = [a * risk_budget / final_total for a in final]

    results = [
        AllocationDecision(
            s.strategy_type, s.symbol, round(a, 2), round(b, 4), True, "promoted",
        )
        for (s, b), a in zip(active, final, strict=False)
    ]
    results.extend(
        AllocationDecision(s.strategy_type, s.symbol, 0.0, round(b, 4), False, r)
        for s, b, r in inactive
    )
    results.sort(key=lambda r: (-r.allocation, r.strategy_type, r.symbol))
    return results


def _compute_hrp_allocations(
    *,
    backtest_results: dict[tuple[str, str], dict],
    live_perf: dict[tuple[str, str], dict],
    risk_budget: float,
    min_sharpe: float = 0.3,
) -> list[AllocationDecision]:
    """HRP-based allocation using PyPortfolioOpt (env-gated upgrade path).

    Builds a returns DataFrame from backtest daily_returns, runs HRP,
    then maps weights back to AllocationDecision objects. Falls back to
    half-Kelly ``_compute_autopilot_allocations`` if pypfopt is unavailable
    or HRP fails.
    """
    try:
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer
    except ImportError:
        logger.warning("pypfopt not available, falling back to half-Kelly")
        return _compute_autopilot_allocations(
            backtest_results=backtest_results,
            live_perf=live_perf,
            risk_budget=risk_budget,
            min_sharpe=min_sharpe,
        )

    import pandas as pd

    # Build returns DataFrame: columns = "strategy_type:symbol", rows = daily returns
    returns_dict: dict[str, list[float]] = {}
    key_map: dict[str, tuple[str, str]] = {}  # col_name -> (strategy_type, symbol)
    for (strategy_type, symbol), bt in backtest_results.items():
        daily_returns = bt.get("daily_returns", [])
        if not daily_returns or len(daily_returns) < 5:
            continue
        blended_sharpe = bt.get("sharpe_ratio", 0.0)
        live = live_perf.get((strategy_type, symbol), {})
        live_sharpe = live.get("sharpe", blended_sharpe)
        blended = 0.6 * live_sharpe + 0.4 * blended_sharpe
        if blended < min_sharpe:
            continue
        col_name = f"{strategy_type}:{symbol}"
        returns_dict[col_name] = daily_returns
        key_map[col_name] = (strategy_type, symbol)

    if not returns_dict:
        logger.warning("HRP: no strategies with sufficient returns data")
        return _compute_autopilot_allocations(
            backtest_results=backtest_results,
            live_perf=live_perf,
            risk_budget=risk_budget,
            min_sharpe=min_sharpe,
        )

    # Align to same length (truncate to shortest)
    min_len = min(len(v) for v in returns_dict.values())
    returns_df = pd.DataFrame({
        k: v[:min_len] for k, v in returns_dict.items()
    })

    optimizer = PortfolioOptimizer()
    weights = optimizer.optimize_hrp(returns_df)
    logger.info("HRP optimization produced %d non-zero weights", sum(1 for w in weights.values() if w > 0.001))

    decisions: list[AllocationDecision] = []
    for col_name, weight in weights.items():
        strategy_type, symbol = key_map[col_name]
        allocation = round(risk_budget * weight, 2)
        bt = backtest_results.get((strategy_type, symbol), {})
        live = live_perf.get((strategy_type, symbol), {})
        blended = 0.6 * live.get("sharpe", bt.get("sharpe_ratio", 0.0)) + 0.4 * bt.get("sharpe_ratio", 0.0)
        decisions.append(AllocationDecision(
            strategy_type=strategy_type,
            symbol=symbol,
            allocation=allocation,
            blended_sharpe=round(blended, 4),
            active=weight > 0.001,
            reason="hrp_promoted" if weight > 0.001 else "hrp_zero_weight",
        ))

    # Add excluded strategies (below min_sharpe or insufficient data)
    included = {(d.strategy_type, d.symbol) for d in decisions}
    for (strategy_type, symbol) in backtest_results:
        if (strategy_type, symbol) not in included:
            decisions.append(AllocationDecision(
                strategy_type=strategy_type,
                symbol=symbol,
                allocation=0.0,
                blended_sharpe=0.0,
                active=False,
                reason="hrp_excluded",
            ))

    decisions.sort(key=lambda r: (-r.allocation, r.strategy_type, r.symbol))
    return decisions


async def _store_autopilot_snapshot(
    redis_conn: object,
    decisions: list[AllocationDecision],
    date_str: str,
) -> None:
    """Store allocation snapshot in Redis DB 3 with 30-day TTL."""
    payload = json.dumps([asdict(d) for d in decisions])
    await redis_conn.set(f"autopilot:snapshot:{date_str}", payload, ex=30 * 86400)  # type: ignore[union-attr]


async def _store_autopilot_log(
    redis_conn: object,
    decisions: list[AllocationDecision],
    date_str: str,
) -> None:
    """Store decision log in Redis DB 3 with 30-day TTL."""
    log_entries = []
    for d in decisions:
        action = "Promoted" if d.active else "Disabled"
        log_entries.append({
            "timestamp": datetime.now(UTC).isoformat(),
            "action": action,
            "strategy_type": d.strategy_type,
            "symbol": d.symbol,
            "allocation": d.allocation,
            "blended_sharpe": d.blended_sharpe,
            "reason": d.reason,
        })
    await redis_conn.set(  # type: ignore[union-attr]
        f"autopilot:log:{date_str}",
        json.dumps(log_entries),
        ex=30 * 86400,
    )


async def _apply_allocations(
    pool: object,
    decisions: list[AllocationDecision],
) -> None:
    """Update strategies table: is_active + risk_budget in parameters JSONB."""
    async with pool.acquire() as conn:  # type: ignore[union-attr]
        for d in decisions:
            await conn.execute(
                """
                UPDATE strategies
                SET is_active = $1,
                    parameters = jsonb_set(
                        COALESCE(parameters, '{}'::jsonb),
                        '{risk_budget}',
                        to_jsonb($2::numeric)
                    ),
                    updated_at = NOW()
                WHERE strategy_type = $3
                  AND parameters->>'symbols' LIKE '%' || $4 || '%'
                """,
                d.active,
                d.allocation,
                d.strategy_type,
                d.symbol,
            )


async def _publish_allocation_changes(
    redis_conn: object,
    decisions: list[AllocationDecision],
    current_state: dict,
) -> None:
    """Publish config:strategy_updated for strategies that changed."""
    for d in decisions:
        key = f"{d.strategy_type}:{d.symbol}"
        prev = current_state.get(key, {})
        if prev.get("active") != d.active or prev.get("allocation") != d.allocation:
            await redis_conn.publish(  # type: ignore[union-attr]
                "config:strategy_updated",
                json.dumps({
                    "strategy_type": d.strategy_type,
                    "symbol": d.symbol,
                    "active": d.active,
                    "allocation": d.allocation,
                    "reason": d.reason,
                }),
            )


def _load_nifty200_symbols() -> list[dict]:
    """Load Nifty 200 symbols from JSON file.

    Checks Docker path first (/app/scripts/), then repo-relative path.
    FIX: parents[4] causes IndexError in Docker where path is only 3 deep.
    """
    # Docker path (always available in container)
    paths = [Path("/app/scripts/nifty200_symbols.json")]
    # Repo-relative path (for local dev)
    try:
        paths.append(
            Path(__file__).resolve().parents[4] / "scripts" / "nifty200_symbols.json"
        )
    except IndexError:
        pass  # Docker: path too shallow, /app path already covers it

    for json_path in paths:
        if json_path.exists():
            with open(json_path) as f:
                data = json.load(f)
            return data.get("indices", []) + data.get("equities", [])

    logger.warning("nifty200_symbols.json not found at any expected path")
    return []


async def _read_guru_top20(redis_db3: object, date_str: str) -> list[str]:
    """Read guru's top-20 symbol list from Redis DB 3.

    Returns empty list if key is missing (graceful degradation).
    """
    raw = await redis_db3.get(f"universe:top20:{date_str}")  # type: ignore[union-attr]
    if raw is None:
        logger.info("AutoPilot: no universe:top20:%s — keeping existing symbols", date_str)
        return []
    try:
        symbols = json.loads(raw)
        if isinstance(symbols, list):
            return [s for s in symbols if isinstance(s, str)]
    except (json.JSONDecodeError, TypeError):
        logger.warning("AutoPilot: malformed universe:top20:%s", date_str)
    return []


async def _read_position_held_symbols(redis_db5: object) -> set[str]:
    """Extract symbols with non-zero qty from engine:positions:snapshot (Redis DB 5).

    Snapshot format (v2):
        {"version": 2, "strategies": [{"positions": [{"symbol": "...", "quantity": N}]}]}
    """
    raw = await redis_db5.get("engine:positions:snapshot")  # type: ignore[union-attr]
    if raw is None:
        return set()
    try:
        snap = json.loads(raw)
        held: set[str] = set()
        for strat in snap.get("strategies", []):
            for pos in strat.get("positions", []):
                qty = pos.get("quantity", 0)
                symbol = pos.get("symbol", "")
                if symbol and qty != 0:
                    held.add(symbol)
        return held
    except (json.JSONDecodeError, TypeError, KeyError):
        logger.warning("AutoPilot: malformed engine:positions:snapshot")
        return set()


async def _assign_symbols_to_strategies(
    pool: object,
    all_symbols: list[str],
) -> int:
    """Update parameters->'symbols' for ALL active strategies in DB.

    Returns the number of rows updated.
    """
    symbols_json = json.dumps(all_symbols)
    async with pool.acquire() as conn:  # type: ignore[union-attr]
        result = await conn.execute(
            """
            UPDATE strategies
            SET parameters = jsonb_set(
                COALESCE(parameters, '{}'::jsonb),
                '{symbols}',
                $1::jsonb
            ),
            updated_at = NOW()
            WHERE is_active = TRUE
            """,
            symbols_json,
        )
    # asyncpg returns "UPDATE N"
    try:
        return int(result.split()[-1])
    except (ValueError, IndexError, AttributeError):
        return 0


async def _write_engine_active_symbols(
    redis_db2: object,
    all_symbols: list[str],
) -> None:
    """Write engine:active_symbols to Redis DB 2 (no TTL)."""
    payload = json.dumps(all_symbols)
    await redis_db2.set("engine:active_symbols", payload)  # type: ignore[union-attr]
    logger.info(
        "AutoPilot: wrote engine:active_symbols (%d symbols) to Redis DB 2",
        len(all_symbols),
    )


# ── Celery task ──────────────────────────────────────────────────────────

try:
    from src.celery_app import app

    @app.task(name="worker.autopilot_daily", bind=True, max_retries=2)
    def autopilot_daily(self: object, risk_budget: float = 20_000) -> dict:
        """Daily auto-pilot: compute allocations and apply changes."""
        return asyncio.run(_autopilot_daily_async(risk_budget))

except ImportError:
    pass  # Allow import without celery (for testing helper functions)


async def _autopilot_daily_async(risk_budget: float) -> dict:
    """Async implementation of autopilot daily task."""
    from ..db import get_redis

    date_str = datetime.now(UTC).strftime("%Y-%m-%d")
    symbols = _load_nifty200_symbols()
    logger.info("AutoPilot: loaded %d symbols", len(symbols))

    # Connect to Redis DB 3 (cache/sim/instruments)
    redis = await get_redis(3)

    try:
        # Read backtest results (written by auto_backtest at 17:30)
        # Key format: backtest:ranking:latest:{strategy_id} (set by _store_ranking)
        # FIX: Was reading backtest:{date}:{type}:{symbol} which never existed.
        backtest_results: dict[tuple[str, str], dict] = {}
        cursor = b"0"
        while True:
            cursor, keys = await redis.scan(cursor, match="backtest:ranking:latest:*", count=100)
            for key in keys:
                key_str = key.decode() if isinstance(key, bytes) else key
                raw = await redis.get(key_str)
                if not raw:
                    continue
                try:
                    data = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
                    strategy_id = data.get("strategy_id", key_str.split(":")[-1])
                    strategy_type = data.get("strategy_type", strategy_id.rsplit("-", 1)[0].replace("-", "_"))
                    # Extract symbol from strategy config or use all symbols
                    bt_symbols = data.get("symbols", [])
                    sharpe = data.get("sharpe_ratio", 0.0)
                    win_rate = data.get("win_rate", 0.0)
                    total_pnl = data.get("total_pnl", 0.0)
                    max_dd = data.get("max_drawdown", 0.0)
                    bt_entry = {
                        "sharpe_ratio": sharpe,
                        "win_rate": win_rate,
                        "total_pnl": total_pnl,
                        "max_drawdown": max_dd,
                        "strategy_id": strategy_id,
                    }
                    # If backtest covers multiple symbols, create an entry per symbol
                    if bt_symbols:
                        for sym in bt_symbols:
                            backtest_results[(strategy_type, sym)] = bt_entry
                    else:
                        # Single-symbol or strategy-level result
                        backtest_results[(strategy_type, strategy_id)] = bt_entry
                except (json.JSONDecodeError, Exception):
                    logger.debug("Failed to parse backtest ranking: %s", key_str)
            if cursor == b"0" or cursor == 0:
                break

        logger.info("AutoPilot: loaded %d backtest results from Redis", len(backtest_results))

        # Read live performance from Redis DB 2
        redis2 = await get_redis(2)
        live_perf: dict[tuple[str, str], dict] = {}
        try:
            keys = await redis2.keys("perf:*:daily_returns")
            for perf_key in keys:
                parts = (
                    perf_key.decode() if isinstance(perf_key, bytes) else perf_key
                )
                # perf:{strategy_id}:daily_returns
                strategy_id = parts.split(":")[1]
                raw = await redis2.get(
                    parts.replace(":daily_returns", f":{date_str}"),
                )
                if raw:
                    try:
                        data = json.loads(raw)
                        st = data.get("strategy_type", strategy_id)
                        sym = data.get("symbol", "")
                        if st and sym:
                            live_perf[(st, sym)] = data
                    except json.JSONDecodeError:
                        pass
        finally:
            await redis2.close()

        # Read walk-forward viability and penalize non-viable strategies.
        # If a strategy's symbol has viable=False from walk-forward validation,
        # set its backtest Sharpe to 0 so the allocator disables it.
        wf_disabled_count = 0
        try:
            cursor_wf = b"0"
            while True:
                cursor_wf, wf_keys = await redis.scan(
                    cursor_wf, match="autonomous:walkforward:results:*", count=100,
                )
                for wf_key in wf_keys:
                    key_str = wf_key.decode() if isinstance(wf_key, bytes) else wf_key
                    wf_data = await redis.hgetall(key_str)
                    if not wf_data:
                        continue
                    viable_str = wf_data.get("viable", wf_data.get(b"viable", b"True"))
                    if isinstance(viable_str, bytes):
                        viable_str = viable_str.decode()
                    if viable_str.lower() == "false":
                        # Extract symbol from key: autonomous:walkforward:results:{symbol}
                        sym = key_str.split(":", 3)[-1] if ":" in key_str else ""
                        # Zero out all backtest entries for this symbol
                        for bt_key in list(backtest_results.keys()):
                            if bt_key[1] == sym:
                                backtest_results[bt_key]["sharpe_ratio"] = 0.0
                                backtest_results[bt_key]["_wf_disabled"] = True
                                wf_disabled_count += 1
                if cursor_wf == b"0" or cursor_wf == 0:
                    break
            if wf_disabled_count:
                logger.info(
                    "AutoPilot: %d strategy-symbol pairs disabled by walk-forward viability",
                    wf_disabled_count,
                )
        except Exception:
            logger.debug("Walk-forward viability check skipped", exc_info=True)

        # Compute allocations
        optimization_method = os.environ.get(
            "PORTFOLIO_OPTIMIZATION_METHOD", "half_kelly",
        )
        if optimization_method == "hrp":
            decisions = _compute_hrp_allocations(
                backtest_results=backtest_results,
                live_perf=live_perf,
                risk_budget=risk_budget,
            )
        else:
            decisions = _compute_autopilot_allocations(
                backtest_results=backtest_results,
                live_perf=live_perf,
                risk_budget=risk_budget,
            )

        if not decisions:
            logger.warning(
                "AutoPilot: no strategies scored — keeping current allocation",
            )
            return {"status": "no_changes", "date": date_str}

        active_count = sum(1 for d in decisions if d.active)
        logger.info(
            "AutoPilot: %d active / %d total strategies",
            active_count,
            len(decisions),
        )

        # Store snapshot + log
        await _store_autopilot_snapshot(redis, decisions, date_str)
        await _store_autopilot_log(redis, decisions, date_str)

        # Apply to DB if we have a database URL
        from ..config import WorkerConfig
        db_url = WorkerConfig().database_url
        if db_url:
            try:
                import asyncpg

                pool = await asyncpg.create_pool(
                    db_url, min_size=1, max_size=3, command_timeout=30,
                )
                try:
                    await _apply_allocations(pool, decisions)
                finally:
                    await pool.close()
            except Exception:
                logger.exception(
                    "AutoPilot: DB apply failed"
                    " — snapshot saved but strategies not updated",
                )

        # Publish changes
        current_state: dict = {}
        await _publish_allocation_changes(redis, decisions, current_state)

        # ── WP3: Assign guru top-20 symbols to all active strategies ──
        symbols_assigned = 0
        try:
            guru_top20 = await _read_guru_top20(redis, date_str)

            # Build the union: guru top-20 + benchmarks + position-held symbols
            all_active_symbols: list[str] = list(guru_top20)
            for bench in _BENCHMARK_SYMBOLS:
                if bench not in all_active_symbols:
                    all_active_symbols.append(bench)

            # Read position-held symbols from Redis DB 5 (OMS)
            redis5 = await get_redis(5)
            try:
                held = await _read_position_held_symbols(redis5)
                for sym in sorted(held):
                    if sym not in all_active_symbols:
                        all_active_symbols.append(sym)
                if held:
                    logger.info("AutoPilot: %d position-held symbols retained", len(held))
            finally:
                await redis5.close()

            if all_active_symbols:
                # Update DB: assign symbols to all active strategies
                if db_url:
                    try:
                        import asyncpg as _apg

                        sym_pool = await _apg.create_pool(
                            db_url, min_size=1, max_size=3, command_timeout=30,
                        )
                        try:
                            symbols_assigned = await _assign_symbols_to_strategies(
                                sym_pool, all_active_symbols,
                            )
                            logger.info(
                                "AutoPilot: assigned %d symbols to %d active strategies",
                                len(all_active_symbols), symbols_assigned,
                            )
                        finally:
                            await sym_pool.close()
                    except Exception:
                        logger.exception("AutoPilot: DB symbol assignment failed")

                # Write engine:active_symbols to Redis DB 2 (session/engine)
                redis2_sym = await get_redis(2)
                try:
                    await _write_engine_active_symbols(redis2_sym, all_active_symbols)
                finally:
                    await redis2_sym.close()

                # Publish config:strategy_updated for each active strategy
                # so brain hot-reloads symbol lists
                active_types = {d.strategy_type for d in decisions if d.active}
                for stype in sorted(active_types):
                    await redis.publish(
                        "config:strategy_updated",
                        json.dumps({
                            "strategy_type": stype,
                            "event": "symbols_rotated",
                            "symbols": all_active_symbols,
                        }),
                    )
            else:
                logger.info("AutoPilot: no guru ranking available — symbols unchanged")
        except Exception:
            logger.exception("AutoPilot: symbol assignment step failed (non-fatal)")

        return {
            "status": "applied",
            "date": date_str,
            "active_count": active_count,
            "total_count": len(decisions),
            "symbols_assigned": symbols_assigned,
        }
    finally:
        await redis.close()

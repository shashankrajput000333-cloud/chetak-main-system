"""Autonomous pipeline dashboard API — training status, battle plan, report card, learning log.

Reads real data from Redis (DB 2/3/4) and TimescaleDB (ml_features schema).
Worker Celery tasks populate these keys; endpoints degrade gracefully to empty defaults.

Includes seed endpoints for triggering ML cold-start and platform readiness.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ....core.auth import require_roles
from ..schemas.autonomous import (
    BattlePlanResponse,
    DataStatusResponse,
    LearningLogResponse,
    ModelListResponse,
    ReadinessStatusResponse,
    RealMoneyToggleResponse,
    ReportCardResponse,
    SeedResponse,
    TrainingStatusResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Request Models ──────────────────────────────────────────────────


class RealMoneyToggleRequest(BaseModel):
    enabled: bool = False


# ── Helpers ─────────────────────────────────────────────────────────


async def _get_redis(request: Request, db: int):
    """Get Redis connection for specified DB via app-level RedisManager."""
    manager = getattr(request.app.state, "redis_manager", None)
    if manager is None:
        return None
    try:
        return await manager.get(db)
    except Exception:
        logger.warning("Redis DB %d unavailable", db, exc_info=True)
        return None


def _get_pool(request: Request):
    """Resolve the asyncpg pool via the application-level Database singleton."""
    from .... import main as main_module

    db_inst = getattr(main_module, "db", None)
    if db_inst is None:
        return None
    pool = getattr(db_inst, "_pool", None)
    return pool


# ── Endpoints ───────────────────────────────────────────────────────


@router.get("/training-status", response_model=TrainingStatusResponse)
async def training_status(request: Request) -> dict:
    """Current status of the autonomous training pipeline stages."""
    redis3 = await _get_redis(request, 3)

    # -- Downloads section (Redis DB 3 hash) --
    downloads = {"status": "idle", "last_run": None, "symbols_count": 0}
    if redis3 is not None:
        try:
            dl_data = await redis3.hgetall("autonomous:download:status")
            if dl_data:
                downloads = {
                    "status": dl_data.get("status", "idle"),
                    "last_run": dl_data.get("last_run"),
                    "symbols_count": int(dl_data.get("completed", 0)),
                }
        except Exception:
            logger.warning("Failed to read download status from Redis", exc_info=True)

    # -- Training section (Redis DB 3 hash) --
    training = {"status": "idle", "last_run": None, "models_trained": 0}
    if redis3 is not None:
        try:
            tr_data = await redis3.hgetall("autonomous:training:status")
            if tr_data:
                training = {
                    "status": tr_data.get("status", "idle"),
                    "last_run": tr_data.get("last_run"),
                    "models_trained": int(tr_data.get("trained", 0)),
                }
        except Exception:
            logger.warning("Failed to read training status from Redis", exc_info=True)

    # -- Walk-forward section (Redis DB 3 hash) --
    walk_forward = {"status": "idle", "last_run": None, "folds_complete": 0}
    if redis3 is not None:
        try:
            wf_data = await redis3.hgetall("autonomous:walkforward:results")
            if wf_data:
                walk_forward = {
                    "status": "complete" if wf_data else "idle",
                    "last_run": wf_data.get("last_run"),
                    "folds_complete": len(
                        [k for k in wf_data if k not in ("last_run", "status")]
                    ),
                }
        except Exception:
            logger.warning("Failed to read walk-forward results from Redis", exc_info=True)

    # -- Features section (DB model count) --
    features = {"status": "idle", "last_run": None, "feature_count": 42}
    pool = _get_pool(request)
    if pool is not None:
        try:
            row = await pool.fetchrow(
                "SELECT COUNT(*) AS cnt, MAX(created_at) AS last_run "
                "FROM ml_features.models"
            )
            if row and row["cnt"] > 0:
                features = {
                    "status": "complete",
                    "last_run": row["last_run"].isoformat() if row["last_run"] else None,
                    "feature_count": 42,  # fixed: EnhancedFeatureEngineer produces 42 features
                }
        except Exception:
            logger.warning("Failed to read model count from DB", exc_info=True)

    return {
        "downloads": downloads,
        "features": features,
        "training": training,
        "walk_forward": walk_forward,
    }


@router.get("/battle-plan", response_model=BattlePlanResponse)
async def battle_plan(request: Request) -> dict:
    """Today's battle plan — regime, allocations, meta-labeler, sizing."""
    # -- Regime from Redis DB 4 --
    regime = {"current": "unknown", "confidence": 0.0, "updated_at": None}
    redis4 = await _get_redis(request, 4)
    if redis4 is not None:
        try:
            raw = await redis4.get("ml:hmm:regime:state")
            if raw:
                state = json.loads(raw)
                regime = {
                    "current": state.get("label", "unknown"),
                    "confidence": float(state.get("probability", 0.0)),
                    "updated_at": state.get("updated_at"),
                }
        except Exception:
            logger.warning("Failed to read regime state from Redis", exc_info=True)

    # -- Allocations from Redis DB 3 (autopilot snapshot) --
    allocations: list[dict] = []
    redis3 = await _get_redis(request, 3)
    if redis3 is not None:
        try:
            date_str = datetime.now(UTC).strftime("%Y-%m-%d")
            raw = await redis3.get(f"autopilot:snapshot:{date_str}")
            if raw:
                entries = json.loads(raw)
                for e in entries:
                    allocations.append({
                        "strategy_type": e.get("strategy_type", ""),
                        "symbol": e.get("symbol", ""),
                        "allocation": e.get("allocation", 0.0),
                        "active": e.get("active", False),
                    })
        except Exception:
            logger.warning("Failed to read autopilot snapshot from Redis", exc_info=True)

    return {
        "regime": regime,
        "allocations": allocations,
        "meta_labeler": {
            "accuracy": 0.0,
            "total_predictions": 0,
            "gate_rate": 0.0,
        },
        "position_sizing": {
            "method": "micro",
            "base_risk_pct": 0.01,
            "max_position_pct": 0.05,
        },
    }


@router.get("/report-card", response_model=ReportCardResponse)
async def report_card(request: Request) -> dict:
    """Performance report card — PnL, accuracy, strategy performance, regime heatmap."""
    accuracy_timeline: list[dict] = []
    strategy_performance: list[dict] = []

    # -- Accuracy timeline from DB (last 30 days) --
    pool = _get_pool(request)
    if pool is not None:
        try:
            rows = await pool.fetch(
                "SELECT date, accuracy, total_trades, winning_trades, "
                "       model_degraded, sharpe_estimate "
                "FROM ml_features.learning_log "
                "ORDER BY date DESC LIMIT 30"
            )
            for row in rows:
                accuracy_timeline.append({
                    "date": row["date"].isoformat() if row["date"] else None,
                    "accuracy": float(row["accuracy"]) if row["accuracy"] is not None else 0.0,
                    "total_trades": row["total_trades"] or 0,
                    "winning_trades": row["winning_trades"] or 0,
                    "model_degraded": row["model_degraded"] or False,
                    "sharpe_estimate": float(row["sharpe_estimate"]) if row["sharpe_estimate"] is not None else 0.0,
                })
        except Exception:
            logger.warning("Failed to read learning_log from DB", exc_info=True)

    # -- Strategy performance from Redis DB 2 (perf:* keys) --
    redis2 = await _get_redis(request, 2)
    if redis2 is not None:
        try:
            cursor = b"0"
            while True:
                cursor, keys = await redis2.scan(cursor, match="perf:*:daily_returns", count=100)
                for key in keys:
                    # key format: perf:<strategy_id>:daily_returns
                    parts = key.split(":")
                    if len(parts) >= 3:
                        strategy_id = parts[1]
                        raw = await redis2.get(key)
                        if raw:
                            try:
                                returns = json.loads(raw)
                                total_pnl = sum(returns) if isinstance(returns, list) else 0.0
                                strategy_performance.append({
                                    "strategy_id": strategy_id,
                                    "total_pnl": round(total_pnl, 2),
                                    "days_traded": len(returns) if isinstance(returns, list) else 0,
                                })
                            except (json.JSONDecodeError, TypeError):
                                pass
                if cursor == b"0" or cursor == 0:
                    break
        except Exception:
            logger.warning("Failed to read perf keys from Redis", exc_info=True)

    return {
        "daily_pnl": [],
        "accuracy_timeline": accuracy_timeline,
        "strategy_performance": strategy_performance,
        "regime_heatmap": [],
    }


@router.get("/learning-log", response_model=LearningLogResponse)
async def learning_log(request: Request) -> dict:
    """Learning log — entries, insights, model history, corrections."""
    entries: list[dict] = []
    insights: list[dict] = []
    model_history: list[dict] = []

    pool = _get_pool(request)
    if pool is not None:
        # -- Learning log entries (last 30) --
        try:
            rows = await pool.fetch(
                "SELECT date, accuracy, profit_factor, sharpe_estimate, "
                "       total_trades, winning_trades, model_degraded, "
                "       retrain_triggered, insights, adjustments, created_at "
                "FROM ml_features.learning_log "
                "ORDER BY date DESC LIMIT 30"
            )
            for row in rows:
                entry = {
                    "date": row["date"].isoformat() if row["date"] else None,
                    "accuracy": float(row["accuracy"]) if row["accuracy"] is not None else 0.0,
                    "profit_factor": float(row["profit_factor"]) if row["profit_factor"] is not None else 0.0,
                    "sharpe_estimate": float(row["sharpe_estimate"]) if row["sharpe_estimate"] is not None else 0.0,
                    "total_trades": row["total_trades"] or 0,
                    "winning_trades": row["winning_trades"] or 0,
                    "model_degraded": row["model_degraded"] or False,
                    "retrain_triggered": row["retrain_triggered"] or False,
                }
                entries.append(entry)

                # Extract insights from JSONB
                row_insights = row["insights"]
                if row_insights:
                    if isinstance(row_insights, str):
                        row_insights = json.loads(row_insights)
                    if isinstance(row_insights, list):
                        for ins in row_insights:
                            insights.append({
                                "date": entry["date"],
                                "insight": ins if isinstance(ins, str) else json.dumps(ins),
                            })
                    elif isinstance(row_insights, dict):
                        insights.append({
                            "date": entry["date"],
                            "insight": json.dumps(row_insights),
                        })
        except Exception:
            logger.warning("Failed to read learning_log from DB", exc_info=True)

        # -- Model history (last 10 models) --
        try:
            rows = await pool.fetch(
                "SELECT symbol, model_type, model_version, cv_accuracy, "
                "       cv_log_loss, cv_brier_score, train_samples, "
                "       training_time_sec, status, created_at "
                "FROM ml_features.models "
                "ORDER BY created_at DESC LIMIT 10"
            )
            for row in rows:
                model_history.append({
                    "symbol": row["symbol"],
                    "model_type": row["model_type"],
                    "model_version": row["model_version"],
                    "cv_accuracy": float(row["cv_accuracy"]) if row["cv_accuracy"] is not None else None,
                    "cv_log_loss": float(row["cv_log_loss"]) if row["cv_log_loss"] is not None else None,
                    "cv_brier_score": float(row["cv_brier_score"]) if row["cv_brier_score"] is not None else None,
                    "train_samples": row["train_samples"],
                    "training_time_sec": float(row["training_time_sec"]) if row["training_time_sec"] is not None else None,
                    "status": row["status"],
                    "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                })
        except Exception:
            logger.warning("Failed to read models from DB", exc_info=True)

    return {
        "entries": entries,
        "insights": insights,
        "model_history": model_history,
        "corrections": [],
    }


@router.get("/models", response_model=ModelListResponse)
async def models_list(request: Request) -> dict:
    """List all trained models."""
    models: list[dict] = []

    # -- DB models (authoritative) --
    pool = _get_pool(request)
    if pool is not None:
        try:
            rows = await pool.fetch(
                "SELECT symbol, model_type, model_version, cv_accuracy, "
                "       cv_log_loss, cv_brier_score, feature_importance, "
                "       hyperparams, train_samples, training_time_sec, "
                "       status, created_at "
                "FROM ml_features.models "
                "ORDER BY created_at DESC LIMIT 50"
            )
            for row in rows:
                fi = row["feature_importance"]
                if isinstance(fi, str):
                    fi = json.loads(fi)
                hp = row["hyperparams"]
                if isinstance(hp, str):
                    hp = json.loads(hp)

                models.append({
                    "symbol": row["symbol"],
                    "model_type": row["model_type"],
                    "model_version": row["model_version"],
                    "cv_accuracy": float(row["cv_accuracy"]) if row["cv_accuracy"] is not None else None,
                    "cv_log_loss": float(row["cv_log_loss"]) if row["cv_log_loss"] is not None else None,
                    "cv_brier_score": float(row["cv_brier_score"]) if row["cv_brier_score"] is not None else None,
                    "feature_importance": fi,
                    "hyperparams": hp,
                    "train_samples": row["train_samples"],
                    "training_time_sec": float(row["training_time_sec"]) if row["training_time_sec"] is not None else None,
                    "status": row["status"],
                    "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                })
        except Exception:
            logger.warning("Failed to read models from DB", exc_info=True)

    # -- Enrich with live status from Redis DB 4 --
    redis4 = await _get_redis(request, 4)
    if redis4 is not None:
        try:
            live_meta: dict[str, dict] = {}
            keys = await redis4.keys("ml:model:*:meta")
            for key in keys:
                raw = await redis4.get(key)
                if raw:
                    data = json.loads(raw)
                    symbol = data.get("symbol", "")
                    live_meta[symbol] = data

            for model in models:
                meta = live_meta.get(model["symbol"])
                if meta:
                    model["live_accuracy"] = meta.get("accuracy_pct")
                    model["prediction_count"] = meta.get("prediction_count", 0)
                    model["champion_model"] = meta.get("champion_model")
        except Exception:
            logger.warning("Failed to enrich models from Redis", exc_info=True)

    return {"models": models}


@router.get("/data-status", response_model=DataStatusResponse)
async def data_status(request: Request) -> dict:
    """Data pipeline health: completeness, latest dates, download progress."""
    # Download progress from Redis DB 3
    download_progress: dict = {}
    redis3 = await _get_redis(request, 3)
    if redis3 is not None:
        try:
            dl_data = await redis3.hgetall("autonomous:download:status")
            if dl_data:
                download_progress = {
                    "status": dl_data.get("status", "idle"),
                    "total": int(dl_data.get("total", 0)),
                    "completed": int(dl_data.get("completed", 0)),
                    "failed": int(dl_data.get("failed", 0)),
                    "skipped": int(dl_data.get("skipped", 0)),
                    "current_symbol": dl_data.get("current_symbol", ""),
                    "circuit_breaker": dl_data.get("circuit_breaker", "closed"),
                    "started_at": dl_data.get("started_at"),
                    "finished_at": dl_data.get("finished_at"),
                    "total_candles": int(dl_data.get("total_candles", 0)),
                }
        except Exception:
            logger.warning("Failed to read download status from Redis", exc_info=True)

    # DB completeness from pool
    daily_stats: dict = {}
    intraday_stats: dict = {}
    pool = _get_pool(request)
    if pool is not None:
        try:
            daily = await pool.fetchrow(
                "SELECT COUNT(DISTINCT symbol) AS n, "
                "MAX(ts)::date AS latest, MIN(ts)::date AS oldest, "
                "COUNT(*) AS total "
                "FROM market_data.ohlcv_daily"
            )
            if daily:
                daily_stats = {
                    "symbols": daily["n"] or 0,
                    "latest": daily["latest"].isoformat() if daily["latest"] else None,
                    "oldest": daily["oldest"].isoformat() if daily["oldest"] else None,
                    "total_candles": daily["total"] or 0,
                }
        except Exception:
            logger.warning("Failed to query daily stats", exc_info=True)

        try:
            intra = await pool.fetchrow(
                "SELECT COUNT(DISTINCT symbol) AS n, "
                "MAX(ts)::date AS latest, COUNT(*) AS total "
                "FROM market_data.ohlcv_1m "
                "WHERE ts > NOW() - INTERVAL '7 days'"
            )
            if intra:
                intraday_stats = {
                    "symbols": intra["n"] or 0,
                    "latest": intra["latest"].isoformat() if intra["latest"] else None,
                    "total_candles_7d": intra["total"] or 0,
                }
        except Exception:
            logger.warning("Failed to query intraday stats", exc_info=True)

    return {
        "download_progress": download_progress,
        "daily": daily_stats,
        "intraday": intraday_stats,
    }


@router.post("/real-money/toggle", response_model=RealMoneyToggleResponse)
async def real_money_toggle(body: RealMoneyToggleRequest, request: Request) -> dict:
    """Toggle real money mode on/off."""
    redis3 = await _get_redis(request, 3)
    config: dict = {}
    if redis3 is not None:
        try:
            # Read existing config (STRING/JSON), merge new fields, write back
            raw = await redis3.get("autopilot:config")
            config = json.loads(raw) if raw else {}
            config["real_money_enabled"] = body.enabled
            config["real_money_toggled_at"] = datetime.now(UTC).isoformat()
            await redis3.set("autopilot:config", json.dumps(config))
        except Exception:
            logger.warning("Failed to write autopilot config to Redis", exc_info=True)
            config = {}

    # Read back current config
    if redis3 is not None and not config:
        try:
            raw = await redis3.get("autopilot:config")
            config = json.loads(raw) if raw else {}
        except Exception:
            logger.warning("Failed to read back autopilot config", exc_info=True)
            config = {}

    return {
        "enabled": body.enabled,
        "status": "updated",
        "config": config,
    }


# ── Seed / Cold-Start Endpoints ─────────────────────────────────────


@router.post("/seed/ml", response_model=SeedResponse)
async def trigger_ml_seed(
    request: Request,
    _: dict = Depends(require_roles("admin")),
) -> dict:
    """Trigger ML readiness: backfill data + train models.

    Dispatches ``ensure_ml_ready(force=True)`` to guru via Celery.
    Returns task_id for tracking.
    """
    from celery import Celery

    worker_app = Celery("chetak-worker", broker="redis://pulse:6379/0")
    result = worker_app.send_task(
        "worker.ensure_ml_ready",
        kwargs={"force": True},
        queue="ml_training",
    )
    return {"task_id": result.id, "status": "queued"}


@router.post("/seed/platform", response_model=SeedResponse)
async def trigger_platform_seed(
    request: Request,
    _: dict = Depends(require_roles("admin")),
) -> dict:
    """Full platform readiness check + training.

    Dispatches ``ensure_platform_ready`` to guru via Celery.
    Returns task_id for tracking.
    """
    from celery import Celery

    worker_app = Celery("chetak-worker", broker="redis://pulse:6379/0")
    result = worker_app.send_task(
        "worker.ensure_platform_ready",
        queue="ml_training",
    )
    return {"task_id": result.id, "status": "queued"}


@router.get("/readiness-status", response_model=ReadinessStatusResponse)
async def readiness_status(request: Request) -> dict:
    """Read the latest platform readiness status from Redis DB 3."""
    redis3 = await _get_redis(request, 3)
    if redis3 is None:
        return {"status": "unknown", "detail": "Redis unavailable"}
    try:
        raw = await redis3.get("platform:readiness:status")
        if raw:
            return json.loads(raw)
    except Exception:
        logger.warning("Failed to read readiness status", exc_info=True)
    return {"status": "not_run", "detail": "No readiness check has completed yet"}

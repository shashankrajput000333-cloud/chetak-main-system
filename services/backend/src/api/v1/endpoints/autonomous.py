"""Autonomous pipeline dashboard API — training status, battle plan, report card, learning log."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


# ── Request Models ──────────────────────────────────────────────────


class RealMoneyToggleRequest(BaseModel):
    enabled: bool = False


# ── Endpoints ───────────────────────────────────────────────────────


@router.get("/training-status")
async def training_status() -> dict:
    """Current status of the autonomous training pipeline stages."""
    return {
        "downloads": {
            "status": "idle",
            "last_run": None,
            "symbols_count": 0,
        },
        "features": {
            "status": "idle",
            "last_run": None,
            "feature_count": 0,
        },
        "training": {
            "status": "idle",
            "last_run": None,
            "models_trained": 0,
        },
        "walk_forward": {
            "status": "idle",
            "last_run": None,
            "folds_complete": 0,
        },
    }


@router.get("/battle-plan")
async def battle_plan() -> dict:
    """Today's battle plan — regime, allocations, meta-labeler, sizing."""
    return {
        "regime": {
            "current": "unknown",
            "confidence": 0.0,
            "updated_at": None,
        },
        "allocations": [],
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


@router.get("/report-card")
async def report_card() -> dict:
    """Performance report card — PnL, accuracy, strategy performance, regime heatmap."""
    return {
        "daily_pnl": [],
        "accuracy_timeline": [],
        "strategy_performance": [],
        "regime_heatmap": [],
    }


@router.get("/learning-log")
async def learning_log() -> dict:
    """Learning log — entries, insights, model history, corrections."""
    return {
        "entries": [],
        "insights": [],
        "model_history": [],
        "corrections": [],
    }


@router.get("/models")
async def models_list() -> dict:
    """List all trained models."""
    return {"models": []}


@router.post("/real-money/toggle")
async def real_money_toggle(body: RealMoneyToggleRequest) -> dict:
    """Toggle real money mode on/off."""
    return {"enabled": body.enabled, "status": "updated"}

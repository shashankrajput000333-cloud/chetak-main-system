"""Response schemas for autonomous (ML pipeline) endpoints.

These schemas use ``extra="allow"`` to be forward-compatible with
evolving response shapes from the ML pipeline.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class _Permissive(BaseModel):
    """Base with extra="allow" for ML pipeline responses."""
    model_config = ConfigDict(extra="allow")


class TrainingStatusResponse(_Permissive):
    downloads: dict[str, Any] = {}
    features: dict[str, Any] = {}
    training: dict[str, Any] = {}
    walk_forward: dict[str, Any] = {}


class BattlePlanResponse(_Permissive):
    regime: dict[str, Any] = {}
    allocations: list[dict[str, Any]] = []
    meta_labeler: dict[str, Any] = {}


class ReportCardResponse(_Permissive):
    daily_pnl: list[Any] = []
    accuracy_timeline: list[Any] = []
    strategy_performance: list[Any] | dict[str, Any] = []
    regime_heatmap: list[Any] = []


class LearningLogResponse(_Permissive):
    entries: list[dict[str, Any]] = []
    insights: list[dict[str, Any]] = []
    model_history: list[dict[str, Any]] = []
    corrections: list[Any] = []


class ModelListResponse(_Permissive):
    models: list[dict[str, Any]] = []


class DataStatusResponse(_Permissive):
    download_progress: dict[str, Any] = {}
    daily: dict[str, Any] = {}
    intraday: dict[str, Any] = {}


class RealMoneyToggleResponse(_Permissive):
    enabled: bool = False
    status: str = ""
    config: dict[str, Any] = {}


class SeedResponse(_Permissive):
    task_id: str = ""
    status: str = "queued"


class ReadinessStatusResponse(_Permissive):
    status: str = "unknown"
    detail: str = ""

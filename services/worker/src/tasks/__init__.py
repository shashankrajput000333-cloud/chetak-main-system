"""Task modules for Celery autodiscovery."""
from __future__ import annotations

from . import (
    alpha_verification_tasks,  # noqa: F401
    attribution_tasks,  # noqa: F401
    autonomous_tasks,  # noqa: F401
    autopilot_tasks,  # noqa: F401
    backtest_tasks,  # noqa: F401
    bhavcopy_tasks,  # noqa: F401
    compliance_report,  # noqa: F401
    daily_narrative,  # noqa: F401
    data_tasks,  # noqa: F401
    feature_store_tasks,  # noqa: F401
    fill_persistence,  # noqa: F401
    fundamentals_tasks,  # noqa: F401
    historical_data,  # noqa: F401
    historical_writer,  # noqa: F401
    institutional_flow_tasks,  # noqa: F401
    instrument_tasks,  # noqa: F401
    maintenance_tasks,  # noqa: F401
    margin_snapshot_tasks,  # noqa: F401
    ml_tasks,  # noqa: F401
    notification_tasks,  # noqa: F401
    order_tasks,  # noqa: F401
    platform_readiness,  # noqa: F401
    reconciliation_tasks,  # noqa: F401
    risk_tasks,  # noqa: F401
    scanner_tasks,  # noqa: F401
    sentiment_tasks,  # noqa: F401
    simulation_tasks,  # noqa: F401
    task_recorder,  # noqa: F401 — registers Celery signal handlers
    universe_ranking_tasks,  # noqa: F401
)

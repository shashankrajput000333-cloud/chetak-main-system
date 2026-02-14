"""Health + Metrics HTTP server for the Strategy Engine (Pod 6).

Uses ``create_health_router`` from chetak-config-common for standard
``/health``, ``/ready``, ``/metrics`` endpoints, plus custom ``/status``.

Endpoints on ``ENGINE_METRICS_PORT`` (default 8002).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from chetak_config_common.health import create_health_router

if TYPE_CHECKING:
    from .engine import StrategyExecutionEngine

_engine: StrategyExecutionEngine | None = None


def _is_ready() -> bool:
    """Readiness: at least one active strategy."""
    if _engine is None:
        return False
    return _engine.active_strategy_count > 0


app = create_health_router(service_name="strategy-engine", pod=6, ready_fn=_is_ready)


def configure(engine: StrategyExecutionEngine) -> None:
    global _engine  # noqa: PLW0603
    _engine = engine


@app.get("/status")
async def status() -> dict:
    if _engine is None:
        return {"status": "not configured"}

    snapshot = _engine.portfolio.snapshot()
    return {
        "status": "running",
        "active_strategies": _engine.active_strategy_count,
        "kill_switch": _engine.kill_switch.get_status(),
        "portfolio": {
            "total_exposure": snapshot.total_exposure,
            "total_pnl": snapshot.total_pnl,
            "drawdown": snapshot.drawdown,
        },
    }

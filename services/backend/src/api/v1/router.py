"""API v1 router -- mounts all endpoint routers."""
from fastapi import APIRouter

from .endpoints import (
    advanced_orders,
    algo_management,
    alpha_attribution,
    alpha_pyramid,
    analytics,
    audit,
    auth,
    autonomous,
    autonomous_lifecycle,
    backtest,
    brokers,
    chat,
    dashboard,
    instruments,
    intelligence,
    journal,
    market_data,
    ml,
    monte_carlo,
    options,
    orchestrator,
    paper_trading,
    reporting,
    risk,
    scanner,
    strategies,
    system_health,
    trading,
    walk_forward,
)

api_router = APIRouter(prefix="/api/v1")

# --- Original routes ---
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(strategies.router, prefix="/strategies", tags=["strategies"])
api_router.include_router(trading.router, prefix="/trading", tags=["trading"])
api_router.include_router(brokers.router, prefix="/brokers", tags=["brokers"])
api_router.include_router(orchestrator.router, prefix="/orchestrator", tags=["orchestrator"])

# --- Stream 1: New endpoint routes ---
api_router.include_router(backtest.router, prefix="/backtest", tags=["backtest"])
api_router.include_router(paper_trading.router, prefix="/paper-trading", tags=["paper-trading"])
api_router.include_router(walk_forward.router, prefix="/walk-forward", tags=["walk-forward"])
api_router.include_router(options.router, prefix="/options", tags=["options"])
api_router.include_router(risk.router, prefix="/risk", tags=["risk"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
api_router.include_router(alpha_attribution.router)
api_router.include_router(monte_carlo.router, prefix="/monte-carlo", tags=["monte-carlo"])
api_router.include_router(scanner.router, prefix="/scanner", tags=["scanner"])
api_router.include_router(reporting.router, prefix="/reports", tags=["reports"])
api_router.include_router(advanced_orders.router, prefix="/advanced-orders", tags=["advanced-orders"])
api_router.include_router(market_data.router, prefix="/market-data", tags=["market-data"])
api_router.include_router(journal.router, prefix="/journal", tags=["journal"])
api_router.include_router(audit.router, prefix="/audit-log", tags=["audit"])
api_router.include_router(instruments.router, prefix="/instruments", tags=["instruments"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(ml.router, prefix="/ml", tags=["ml"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
api_router.include_router(intelligence.router, prefix="/intelligence", tags=["intelligence"])
api_router.include_router(autonomous.router, prefix="/autonomous", tags=["autonomous"])
api_router.include_router(autonomous_lifecycle.router, prefix="/autonomous", tags=["autonomous-lifecycle"])
api_router.include_router(system_health.router, prefix="/system", tags=["system"])
api_router.include_router(risk.admin_router, prefix="/admin", tags=["admin"])

# --- Alpha Pyramid (ML alpha generation monitoring) ---
api_router.include_router(alpha_pyramid.router, prefix="/alpha-pyramid", tags=["alpha-pyramid"])

# --- SEBI Compliance: Algo Registry ---
api_router.include_router(algo_management.router, prefix="/algos", tags=["algos"])

# --- CQRS Read Models (optional: requires chetak-projections) ---
try:
    from .endpoints import queries

    api_router.include_router(queries.router, prefix="/queries", tags=["queries"])
except ImportError:
    pass

"""API v1 router -- mounts all endpoint routers."""
from fastapi import APIRouter
from .endpoints import auth, strategies, trading, brokers, orchestrator

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(strategies.router, prefix="/strategies", tags=["strategies"])
api_router.include_router(trading.router, prefix="/trading", tags=["trading"])
api_router.include_router(brokers.router, prefix="/brokers", tags=["brokers"])
api_router.include_router(orchestrator.router, prefix="/orchestrator", tags=["orchestrator"])

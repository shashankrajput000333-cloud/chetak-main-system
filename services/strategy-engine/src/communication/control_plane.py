"""ControlPlane -- gRPC server for Orchestrator (Pod 5) commands.

Listens on :50061 for deploy/undeploy/pause/resume strategy requests
from the Orchestrator. Translates gRPC requests into engine method calls.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import grpc

from ..models import StrategyConfig

if TYPE_CHECKING:
    from ..engine import StrategyExecutionEngine

logger = logging.getLogger(__name__)

# Pre-load well-known protobuf types needed by generated stubs.
# In protobuf 5.29+, these must be in the descriptor pool before
# AddSerializedFile() is called for protos that reference them.
try:
    import google.protobuf.timestamp_pb2  # noqa: F401
except Exception:
    pass

# Try to import generated stubs; gracefully degrade if not available
try:
    from chetak_stubs.orchestrator.v1 import (
        orchestrator_service_pb2,
        orchestrator_service_pb2_grpc,
    )
except Exception:
    orchestrator_service_pb2 = None
    orchestrator_service_pb2_grpc = None


def _request_to_config(request) -> StrategyConfig:
    """Convert StartStrategyRequest to StrategyConfig."""
    params = dict(request.parameters) if request.parameters else {}
    symbols_str = params.get("symbols", "")
    symbols = [s.strip() for s in symbols_str.split(",") if s.strip()] if symbols_str else []
    return StrategyConfig(
        strategy_id=request.strategy_id,
        name=params.get("name", request.strategy_id),
        strategy_type=params.get("strategy_type", "ema_crossover"),
        symbols=symbols,
        params={k: v for k, v in params.items() if k not in ("name", "strategy_type", "symbols", "risk_budget", "max_position_size")},
        risk_budget=float(params.get("risk_budget", 50_000.0)),
        max_position_size=int(params.get("max_position_size", 100)),
        enabled=True,
    )


class ControlPlaneServicer:
    """gRPC servicer that delegates to StrategyExecutionEngine."""

    def __init__(self, engine: StrategyExecutionEngine) -> None:
        self._engine = engine

    async def deploy_strategy(self, config: StrategyConfig) -> None:
        """Deploy a strategy instance."""
        await self._engine.deploy_strategy(config)

    async def undeploy_strategy(self, strategy_id: str) -> None:
        """Stop and remove a strategy instance."""
        await self._engine.undeploy_strategy(strategy_id)

    def pause_strategy(self, strategy_id: str, reason: str = "orchestrator") -> None:
        """Halt a strategy via kill switch (no new orders)."""
        self._engine.kill_switch.halt_strategy(strategy_id, reason)

    def resume_strategy(self, strategy_id: str) -> None:
        """Resume a halted strategy."""
        self._engine.kill_switch.resume_strategy(strategy_id)

    def get_status(self) -> dict:
        """Return engine status for ListStrategies response."""
        snapshot = self._engine.portfolio.snapshot()
        kill_status = self._engine.kill_switch.get_status()
        strategies = []
        for s in snapshot.strategies:
            strategies.append({
                "strategy_id": s.strategy_id,
                "open_positions": s.open_position_count,
                "exposure": s.total_exposure,
                "pnl": s.total_pnl,
            })
        return {
            "strategies": strategies,
            "kill_switch": kill_status,
            "total_exposure": snapshot.total_exposure,
            "total_pnl": snapshot.total_pnl,
        }


class ControlPlaneServer:
    """gRPC server on :50061 for Orchestrator commands."""

    def __init__(
        self,
        engine: StrategyExecutionEngine,
        port: int = 50061,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self._engine = engine
        self._port = port
        self._loop = loop
        self._server: grpc.aio.Server | None = None

    async def start(self) -> None:
        """Start the gRPC server."""
        if orchestrator_service_pb2 is None or orchestrator_service_pb2_grpc is None:
            logger.warning(
                "Orchestrator gRPC stubs not available. Control plane disabled."
            )
            return

        self._server = grpc.aio.server()
        servicer = ControlPlaneServicer(self._engine)
        loop = self._loop or asyncio.get_running_loop()

        # Implement the servicer interface expected by the generated code
        class OrchestratorServicer(orchestrator_service_pb2_grpc.OrchestratorServiceServicer):
            def __init__(self, cp: ControlPlaneServicer, event_loop: asyncio.AbstractEventLoop) -> None:
                self._cp = cp
                self._loop = event_loop

            def StartStrategy(self, request, context):
                config = _request_to_config(request)
                try:
                    future = asyncio.run_coroutine_threadsafe(
                        self._cp.deploy_strategy(config), self._loop
                    )
                    future.result(timeout=30)
                except Exception as e:
                    context.set_code(grpc.StatusCode.INTERNAL)
                    context.set_details(str(e))
                    return orchestrator_service_pb2.StrategyResponse(
                        success=False, message=str(e)
                    )
                return orchestrator_service_pb2.StrategyResponse(
                    success=True,
                    message="deployed",
                    strategy=orchestrator_service_pb2.Strategy(
                        id=config.strategy_id,
                        name=config.name,
                        status="active",
                        symbols=config.symbols,
                    ),
                )

            def StopStrategy(self, request, context):
                try:
                    future = asyncio.run_coroutine_threadsafe(
                        self._cp.undeploy_strategy(request.strategy_id), self._loop
                    )
                    future.result(timeout=30)
                except Exception as e:
                    context.set_code(grpc.StatusCode.INTERNAL)
                    context.set_details(str(e))
                    return orchestrator_service_pb2.StrategyResponse(
                        success=False, message=str(e)
                    )
                return orchestrator_service_pb2.StrategyResponse(
                    success=True,
                    message="stopped",
                    strategy=orchestrator_service_pb2.Strategy(
                        id=request.strategy_id,
                        status="stopped",
                    ),
                )

            def ListStrategies(self, request, context):
                status = self._cp.get_status()
                strategies = []
                for s in status["strategies"]:
                    strategies.append(
                        orchestrator_service_pb2.Strategy(
                            id=s["strategy_id"],
                            status="active",
                        )
                    )
                return orchestrator_service_pb2.ListStrategiesResponse(
                    strategies=strategies
                )

        orchestrator_service_pb2_grpc.add_OrchestratorServiceServicer_to_server(
            OrchestratorServicer(servicer, loop), self._server
        )

        listen_addr = f"[::]:{self._port}"
        self._server.add_insecure_port(listen_addr)
        await self._server.start()
        logger.info("Control plane gRPC server started on %s", listen_addr)

    async def stop(self) -> None:
        """Graceful shutdown of the gRPC server."""
        if self._server:
            await self._server.stop(grace=5)
            self._server = None
            logger.info("Control plane gRPC server stopped")

"""gRPC-based OMS Gateway -- remote implementation (stub).

Used when OMS_MODE=remote to delegate order operations to a
separate OMS microservice via gRPC.
"""
from __future__ import annotations

from chetak_models.order import OrderAck, OrderRequest

from .gateway_abc import OMSGateway
from .models import ManagedOrder

__all__ = ["GrpcOMSGateway"]


class GrpcOMSGateway(OMSGateway):
    """Remote OMS gateway via gRPC (not yet implemented).

    Placeholder for future microservice split where OMS runs as a
    standalone service and the backend communicates via gRPC.
    """

    def __init__(self, grpc_target: str = "localhost:50052") -> None:
        self._target = grpc_target

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        raise NotImplementedError("GrpcOMSGateway.submit_order not yet implemented")

    async def cancel_order(self, order_id: str, reason: str = "user_cancel") -> OrderAck:
        raise NotImplementedError("GrpcOMSGateway.cancel_order not yet implemented")

    async def record_fill(
        self,
        order_id: str,
        fill_qty: int,
        fill_price: float,
        broker_fill_id: str = "",
        fees: float = 0.0,
    ) -> None:
        raise NotImplementedError("GrpcOMSGateway.record_fill not yet implemented")

    def get_order(self, order_id: str) -> ManagedOrder | None:
        raise NotImplementedError("GrpcOMSGateway.get_order not yet implemented")

    def get_open_orders(self, symbol: str | None = None) -> list[ManagedOrder]:
        raise NotImplementedError("GrpcOMSGateway.get_open_orders not yet implemented")

    @property
    def total_orders(self) -> int:
        raise NotImplementedError("GrpcOMSGateway.total_orders not yet implemented")

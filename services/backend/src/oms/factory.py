"""OMS Gateway factory -- selects implementation based on OMS_MODE.

Usage::

    from src.oms.factory import create_oms_gateway

    gateway = create_oms_gateway()   # respects OMS_MODE env var
"""
from __future__ import annotations

import os

from .gateway_abc import OMSGateway

__all__ = ["create_oms_gateway"]


def create_oms_gateway() -> OMSGateway:
    """Create the appropriate OMSGateway based on OMS_MODE env var.

    - ``local`` (default): in-process LocalOMSGateway
    - ``remote``: gRPC-based GrpcOMSGateway (not yet implemented)
    """
    mode = os.getenv("OMS_MODE", "local").lower()
    if mode == "remote":
        raise RuntimeError(
            "OMS_MODE=remote is not yet implemented. "
            "GrpcOMSGateway methods are all stubs (NotImplementedError). "
            "Use OMS_MODE=local (default)."
        )

    from .gateway import LocalOMSGateway

    return LocalOMSGateway()

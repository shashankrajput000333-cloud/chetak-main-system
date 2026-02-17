"""gRPC subpackage -- TickService server for Strategy Engine streaming.

Re-exports key classes for backward compatibility so that existing imports
from ``src.grpc_service`` continue to resolve via the re-export shim at
the ``src`` level.
"""

from __future__ import annotations

from .grpc_service import TickServicer, start_grpc_server

__all__ = [
    "TickServicer",
    "start_grpc_server",
]

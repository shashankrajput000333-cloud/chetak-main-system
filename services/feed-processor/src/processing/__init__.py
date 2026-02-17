"""Processing subpackage -- tick processing, dispatch, and binary codec.

Re-exports key classes for backward compatibility so that existing imports
from ``src.processor``, ``src.dispatcher``, ``src.codec`` continue to resolve
via the re-export shims at the ``src`` level.
"""

from __future__ import annotations

from .codec import TICK_BYTES, BinaryTickCodec
from .dispatcher import CircuitBreaker, TieredDispatcher
from .processor import OptimizedFeedProcessor

__all__ = [
    "BinaryTickCodec",
    "CircuitBreaker",
    "OptimizedFeedProcessor",
    "TICK_BYTES",
    "TieredDispatcher",
]

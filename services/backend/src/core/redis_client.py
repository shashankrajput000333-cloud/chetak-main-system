"""Redis multi-DB client for Backend (Pod 5).

Re-exports ``RedisManager`` from the shared ``chetak-infra-common`` package.
Existing imports (``from .core.redis_client import RedisManager``) continue
to work unchanged.
"""
from __future__ import annotations

from chetak_infra_common import RedisManager

__all__ = ["RedisManager"]

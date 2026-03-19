"""Service layer — Q-Logic ABCs and implementations.

Services encapsulate business logic between API endpoints (Q-Command)
and repositories (Q-Adapter).  They have ZERO imports from redis,
asyncpg, kafka, or any other infrastructure library.
"""
from __future__ import annotations

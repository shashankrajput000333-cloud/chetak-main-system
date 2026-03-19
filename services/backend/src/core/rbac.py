"""Role-Based Access Control (RBAC) — permission matrix and dependency guards.

Extends the existing ``require_roles()`` in ``auth.py`` with a granular
permission system.  Roles define WHAT a user can do; permissions define
HOW MUCH they can do.

Roles
-----
* **admin** — Full access.  Kill switch, strategy deploy, system config.
* **trader** — Order placement, strategy parameter changes, journal.
* **viewer** — Read-only access to dashboards, analytics, reports.
* **system** — Internal service-to-service calls (API key auth).

Usage::

    from src.core.rbac import require_permission, Permission

    @router.post("/kill-switch/activate")
    async def activate(user=Depends(require_permission(Permission.KILL_SWITCH_MANAGE))):
        ...
"""
from __future__ import annotations

import logging
from enum import Enum
from typing import Any

from fastapi import Depends, HTTPException, status

from .auth import get_current_user

logger = logging.getLogger(__name__)


class Permission(str, Enum):
    """Granular permissions (mapped to roles below)."""

    # Strategy
    STRATEGY_READ = "strategy:read"
    STRATEGY_CREATE = "strategy:create"
    STRATEGY_UPDATE = "strategy:update"
    STRATEGY_DELETE = "strategy:delete"
    STRATEGY_DEPLOY = "strategy:deploy"

    # Trading
    ORDER_PLACE = "order:place"
    ORDER_CANCEL = "order:cancel"
    ORDER_READ = "order:read"
    POSITION_READ = "position:read"
    POSITION_CLOSE = "position:close"

    # Risk
    RISK_READ = "risk:read"
    KILL_SWITCH_MANAGE = "kill_switch:manage"
    STRATEGY_HALT = "strategy:halt"

    # Analytics
    ANALYTICS_READ = "analytics:read"
    REPORT_READ = "report:read"
    JOURNAL_READ = "journal:read"
    JOURNAL_WRITE = "journal:write"

    # Market Data
    MARKET_DATA_READ = "market_data:read"
    DATA_DOWNLOAD = "data:download"

    # ML / Intelligence
    ML_READ = "ml:read"
    ML_TRIGGER = "ml:trigger"
    INTELLIGENCE_READ = "intelligence:read"
    AUTOPILOT_MANAGE = "autopilot:manage"

    # System
    SYSTEM_READ = "system:read"
    SYSTEM_CONFIG = "system:config"
    AUDIT_READ = "audit:read"
    USER_MANAGE = "user:manage"


# Role → Permission mapping
_ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "admin": frozenset(Permission),  # All permissions
    "trader": frozenset({
        Permission.STRATEGY_READ, Permission.STRATEGY_CREATE,
        Permission.STRATEGY_UPDATE,
        Permission.ORDER_PLACE, Permission.ORDER_CANCEL,
        Permission.ORDER_READ, Permission.POSITION_READ,
        Permission.POSITION_CLOSE,
        Permission.RISK_READ,
        Permission.ANALYTICS_READ, Permission.REPORT_READ,
        Permission.JOURNAL_READ, Permission.JOURNAL_WRITE,
        Permission.MARKET_DATA_READ,
        Permission.ML_READ, Permission.INTELLIGENCE_READ,
        Permission.SYSTEM_READ,
    }),
    "viewer": frozenset({
        Permission.STRATEGY_READ,
        Permission.ORDER_READ, Permission.POSITION_READ,
        Permission.RISK_READ,
        Permission.ANALYTICS_READ, Permission.REPORT_READ,
        Permission.JOURNAL_READ,
        Permission.MARKET_DATA_READ,
        Permission.ML_READ, Permission.INTELLIGENCE_READ,
        Permission.SYSTEM_READ,
    }),
    "system": frozenset({
        Permission.ORDER_READ, Permission.POSITION_READ,
        Permission.RISK_READ, Permission.SYSTEM_READ,
        Permission.MARKET_DATA_READ,
    }),
}


def has_permission(role: str, permission: Permission) -> bool:
    """Check if a role has a specific permission."""
    perms = _ROLE_PERMISSIONS.get(role, frozenset())
    return permission in perms


def get_permissions(role: str) -> frozenset[Permission]:
    """Get all permissions for a role."""
    return _ROLE_PERMISSIONS.get(role, frozenset())


def require_permission(*permissions: Permission):
    """FastAPI dependency that checks user has ALL specified permissions.

    Usage::

        @router.post("/orders")
        async def place_order(
            user=Depends(require_permission(Permission.ORDER_PLACE)),
        ):
            ...
    """
    async def dependency(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        role = str(user.get("role", "viewer"))
        user_perms = _ROLE_PERMISSIONS.get(role, frozenset())

        for perm in permissions:
            if perm not in user_perms:
                logger.warning(
                    "RBAC denied: user=%s role=%s missing=%s",
                    user.get("sub", "?"), role, perm.value,
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission '{perm.value}' required",
                )
        return user

    return dependency

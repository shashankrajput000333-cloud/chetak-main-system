"""Audit trail -- log all sensitive operations.

Logs every:
  - Login/logout
  - Order placement/cancel/modification
  - Strategy deploy/undeploy
  - Risk policy change
  - Config change
  - User/role changes

Each entry includes:
  - user_id, IP address, timestamp
  - action, resource_type, resource_id
  - old_value, new_value (for changes)
  - result (success/failure)
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

logger = logging.getLogger("audit")


class AuditAction(str, Enum):
    """Enumeration of auditable actions."""

    # Authentication
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    TOKEN_REFRESH = "token_refresh"
    PASSWORD_CHANGE = "password_change"

    # Orders
    ORDER_PLACED = "order_placed"
    ORDER_CANCELLED = "order_cancelled"
    ORDER_MODIFIED = "order_modified"
    ORDER_FILLED = "order_filled"
    ORDER_REJECTED = "order_rejected"

    # Strategies
    STRATEGY_DEPLOYED = "strategy_deployed"
    STRATEGY_UNDEPLOYED = "strategy_undeployed"
    STRATEGY_MODIFIED = "strategy_modified"

    # Risk
    RISK_POLICY_CHANGED = "risk_policy_changed"
    KILL_SWITCH_ACTIVATED = "kill_switch_activated"
    KILL_SWITCH_DEACTIVATED = "kill_switch_deactivated"
    RISK_BREACH = "risk_breach"

    # Config
    CONFIG_CHANGED = "config_changed"
    BROKER_CONNECTED = "broker_connected"
    BROKER_DISCONNECTED = "broker_disconnected"

    # User management
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    USER_DELETED = "user_deleted"
    ROLE_CHANGED = "role_changed"


@dataclass
class AuditEntry:
    """Single audit trail entry."""

    action: str
    user_id: int | None = None
    username: str = ""
    ip_address: str = ""
    resource_type: str = ""  # e.g. "order", "strategy", "user"
    resource_id: str = ""
    old_value: Any = None
    new_value: Any = None
    result: str = "success"  # success or failure
    details: str = ""
    timestamp: str = ""
    request_id: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        d = asdict(self)
        # Serialize complex values
        for key in ("old_value", "new_value"):
            if d[key] is not None and not isinstance(d[key], (str, int, float, bool)):
                try:
                    d[key] = json.dumps(d[key], default=str)
                except Exception:
                    d[key] = str(d[key])
        return d


class AuditLogger:
    """Central audit logging facility.

    Writes audit entries to:
    1. Structured log (always)
    2. Database audit_log table (if DB pool configured)
    3. Kafka audit topic (if Kafka configured)

    Usage::

        audit = AuditLogger()
        audit.configure(db_pool=pool, kafka=kafka_client)

        audit.log(
            AuditAction.ORDER_PLACED,
            user_id=1, ip_address="10.0.0.1",
            resource_type="order", resource_id="ORD-123",
            new_value={"symbol": "RELIANCE", "qty": 100},
        )
    """

    def __init__(self) -> None:
        self._db_pool = None
        self._kafka = None
        self._enabled = True

    def configure(self, db_pool=None, kafka=None) -> None:
        """Configure persistence backends."""
        self._db_pool = db_pool
        self._kafka = kafka

    def log(
        self,
        action: AuditAction | str,
        user_id: int | None = None,
        username: str = "",
        ip_address: str = "",
        resource_type: str = "",
        resource_id: str = "",
        old_value: Any = None,
        new_value: Any = None,
        result: str = "success",
        details: str = "",
        request_id: str = "",
    ) -> AuditEntry:
        """Log an audit event synchronously (structured log only).

        For async persistence (DB + Kafka), use log_async().
        """
        entry = AuditEntry(
            action=action.value if isinstance(action, AuditAction) else action,
            user_id=user_id,
            username=username,
            ip_address=ip_address,
            resource_type=resource_type,
            resource_id=resource_id,
            old_value=old_value,
            new_value=new_value,
            result=result,
            details=details,
            request_id=request_id,
        )

        # Always log to structured logger
        logger.info(
            "AUDIT | action=%s user=%s(%s) ip=%s resource=%s:%s result=%s",
            entry.action,
            entry.username or entry.user_id,
            entry.user_id,
            entry.ip_address,
            entry.resource_type,
            entry.resource_id,
            entry.result,
            extra={"audit_entry": entry.to_dict()},
        )

        return entry

    async def log_async(
        self,
        action: AuditAction | str,
        user_id: int | None = None,
        username: str = "",
        ip_address: str = "",
        resource_type: str = "",
        resource_id: str = "",
        old_value: Any = None,
        new_value: Any = None,
        result: str = "success",
        details: str = "",
        request_id: str = "",
    ) -> AuditEntry:
        """Log an audit event with async persistence."""
        entry = self.log(
            action, user_id, username, ip_address,
            resource_type, resource_id, old_value, new_value,
            result, details, request_id,
        )

        # Persist to database
        if self._db_pool:
            try:
                async with self._db_pool.acquire() as conn:
                    await conn.execute(
                        """
                        INSERT INTO audit_log (
                            action, user_id, username, ip_address,
                            resource_type, resource_id,
                            old_value, new_value, result, details,
                            request_id, created_at
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, NOW())
                        """,
                        entry.action,
                        entry.user_id,
                        entry.username,
                        entry.ip_address,
                        entry.resource_type,
                        entry.resource_id,
                        json.dumps(entry.old_value, default=str) if entry.old_value else None,
                        json.dumps(entry.new_value, default=str) if entry.new_value else None,
                        entry.result,
                        entry.details,
                        entry.request_id,
                    )
            except Exception:
                logger.exception("Failed to persist audit entry to DB")

        # Publish to Kafka
        if self._kafka:
            try:
                await self._kafka.publish("audit-events", entry.to_dict(), key=entry.action)
            except Exception:
                logger.exception("Failed to publish audit entry to Kafka")

        return entry


# Global singleton
audit_logger = AuditLogger()

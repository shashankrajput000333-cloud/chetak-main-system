"""Session revocation service -- delegates to Redis or in-app fallback."""
from __future__ import annotations

import json
import logging
from typing import Any

from ..notifications.in_app_notifier import in_app_notifier

logger = logging.getLogger(__name__)


async def revoke_session(
    username: str,
    request_id: str,
    redis_manager: Any | None = None,
    revoke_channel: str = "auth:session_revoked",
) -> None:
    """Revoke a user session, broadcasting via Redis or falling back to in-app."""
    published = False
    if redis_manager is not None:
        try:
            sessions_redis = await redis_manager.get(2)
            await sessions_redis.publish(
                revoke_channel,
                json.dumps({
                    "event": "session_revoked",
                    "username": username,
                    "request_id": request_id,
                }),
            )
            published = True
        except Exception:
            logger.warning("Redis publish failed for session revocation", exc_info=True)

    if not published:
        await in_app_notifier.broadcast_user(
            username,
            {
                "type": "session_revoked",
                "schema_version": "1.1",
                "request_id": request_id,
                "message": "Logged out. Please sign in again.",
            },
        )
        await in_app_notifier.disconnect_user(username, code=4001, reason="session_revoked")

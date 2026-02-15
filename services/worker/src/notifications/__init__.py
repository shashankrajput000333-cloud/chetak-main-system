"""Notification Channel registry -- Open/Closed extension point.

Register new notification channels using the ``@register_channel`` decorator.
The ``NotificationDispatcher`` sends messages to all enabled channels or a
specific one by name.

Example::

    from .registry import NotificationChannel, register_channel

    @register_channel("telegram")
    class TelegramChannel(NotificationChannel):
        ...
"""

from .registry import (
    CHANNEL_REGISTRY,
    NotificationChannel,
    NotificationDispatcher,
    get_channel,
    register_channel,
)

__all__ = [
    "NotificationChannel",
    "NotificationDispatcher",
    "CHANNEL_REGISTRY",
    "register_channel",
    "get_channel",
]

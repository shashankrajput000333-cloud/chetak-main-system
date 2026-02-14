"""Notification service module.

Handles Telegram bot alerts, in-app notifications via WebSocket,
and alert routing for risk breaches, order fills, and system events.

Components:
- TelegramBot: Send alerts to Telegram channels/users
- InAppNotifier: Push notifications to frontend via WebSocket
- AlertRouter: Route risk/trade/system alerts to appropriate channels
"""

from .in_app_notifier import InAppNotifier, in_app_notifier

__all__ = ["InAppNotifier", "in_app_notifier"]

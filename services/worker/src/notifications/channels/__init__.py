"""Built-in notification channels -- auto-registered via decorators."""

from .builtin_channels import EmailChannel, LogChannel, TelegramChannel

__all__ = ["TelegramChannel", "EmailChannel", "LogChannel"]

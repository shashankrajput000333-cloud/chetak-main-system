"""Shared structlog configuration for all Chetak services.

Usage::

    from chetak_config_common.logging import configure_logging, get_logger

    # At service startup:
    configure_logging(service_name="chetak-strategy-engine", json_output=True)

    # In modules:
    logger = get_logger(__name__)
    logger.info("order_placed", symbol="NIFTY", qty=50)

Backward-compatible with stdlib ``logging.getLogger(__name__)``:
structlog is configured to wrap stdlib loggers, so existing ``logger.info(...)``
calls continue to work but gain structured context and JSON output.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

_configured = False


def configure_logging(
    *,
    service_name: str,
    json_output: bool = True,
    level: str = "INFO",
    bind_defaults: dict[str, Any] | None = None,
) -> None:
    """Configure structlog + stdlib logging for a Chetak service.

    Args:
        service_name: Service identifier bound to every log line.
        json_output: True for JSON (production), False for colored console (dev).
        level: Root log level (DEBUG, INFO, WARNING, ERROR).
        bind_defaults: Extra key-value pairs bound to every log event.
    """
    global _configured  # noqa: PLW0603

    try:
        import structlog
    except ImportError:
        # structlog not installed — configure stdlib fallback
        logging.basicConfig(
            level=getattr(logging, level.upper(), logging.INFO),
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            stream=sys.stderr,
        )
        _configured = True
        return

    # Shared processors for both structlog and stdlib loggers
    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    if json_output:
        renderer: Any = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Configure stdlib root logger to route through structlog
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Remove existing handlers to avoid duplicate output
    root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
        foreign_pre_chain=shared_processors,
    ))
    root_logger.addHandler(handler)

    # Bind service context to all loggers via contextvars
    structlog.contextvars.clear_contextvars()
    defaults = {"service": service_name}
    if bind_defaults:
        defaults.update(bind_defaults)
    structlog.contextvars.bind_contextvars(**defaults)

    _configured = True


def get_logger(name: str | None = None, **initial_bind: Any) -> Any:
    """Get a structlog-wrapped logger.

    Falls back to stdlib ``logging.getLogger`` if structlog is not installed.
    """
    try:
        import structlog

        log = structlog.get_logger(name)
        if initial_bind:
            log = log.bind(**initial_bind)
        return log
    except ImportError:
        return logging.getLogger(name)


def is_configured() -> bool:
    """Return True if logging has been configured."""
    return _configured

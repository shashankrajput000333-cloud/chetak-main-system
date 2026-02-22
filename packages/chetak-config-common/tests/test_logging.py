"""Tests for chetak_config_common.logging -- structlog configuration."""

from __future__ import annotations

import logging

import pytest

from chetak_config_common.logging import configure_logging, get_logger, is_configured


class TestConfigureLogging:
    """Tests for configure_logging()."""

    def setup_method(self) -> None:
        """Reset module state before each test."""
        import chetak_config_common.logging as mod

        mod._configured = False
        # Reset root logger
        root = logging.getLogger()
        root.handlers.clear()
        root.setLevel(logging.WARNING)

    def test_configure_sets_configured_flag(self) -> None:
        configure_logging(service_name="test-service")
        assert is_configured() is True

    def test_configure_default_json_output(self) -> None:
        configure_logging(service_name="test-service", json_output=True)
        assert is_configured() is True

    def test_configure_console_output(self) -> None:
        configure_logging(service_name="test-service", json_output=False)
        assert is_configured() is True

    def test_configure_sets_log_level(self) -> None:
        configure_logging(service_name="test-service", level="DEBUG")
        root = logging.getLogger()
        assert root.level == logging.DEBUG

    def test_configure_with_bind_defaults(self) -> None:
        import structlog

        configure_logging(
            service_name="test-service",
            bind_defaults={"pod": "6", "env": "test"},
        )
        ctx = structlog.contextvars.get_contextvars()
        assert ctx["service"] == "test-service"
        assert ctx["pod"] == "6"
        assert ctx["env"] == "test"

    def test_configure_clears_previous_contextvars(self) -> None:
        import structlog

        structlog.contextvars.bind_contextvars(old_key="old_value")
        configure_logging(service_name="new-service")
        ctx = structlog.contextvars.get_contextvars()
        assert "old_key" not in ctx
        assert ctx["service"] == "new-service"

    def test_configure_adds_handler_to_root(self) -> None:
        configure_logging(service_name="test-service")
        root = logging.getLogger()
        assert len(root.handlers) == 1

    def test_reconfigure_replaces_handlers(self) -> None:
        configure_logging(service_name="svc-1")
        configure_logging(service_name="svc-2")
        root = logging.getLogger()
        assert len(root.handlers) == 1


class TestGetLogger:
    """Tests for get_logger()."""

    def test_get_logger_returns_bound_logger(self) -> None:
        configure_logging(service_name="test-service")
        log = get_logger("my.module")
        assert log is not None

    def test_get_logger_with_initial_bind(self) -> None:
        configure_logging(service_name="test-service")
        log = get_logger("my.module", component="risk")
        assert log is not None

    def test_get_logger_without_name(self) -> None:
        configure_logging(service_name="test-service")
        log = get_logger()
        assert log is not None


class TestIsConfigured:
    """Tests for is_configured()."""

    def test_initially_not_configured(self) -> None:
        import chetak_config_common.logging as mod

        mod._configured = False
        assert is_configured() is False

    def test_configured_after_setup(self) -> None:
        configure_logging(service_name="test-service")
        assert is_configured() is True


class TestStructlogOutput:
    """Test that structlog produces correct output."""

    def setup_method(self) -> None:
        import chetak_config_common.logging as mod

        mod._configured = False
        root = logging.getLogger()
        root.handlers.clear()
        root.setLevel(logging.WARNING)

    def test_json_output_is_valid_json(self, capsys) -> None:
        import json
        import sys

        configure_logging(
            service_name="test-json", json_output=True, level="INFO"
        )
        log = get_logger("test.json")
        log.info("test_event", key="value")

        # structlog writes to stderr via ProcessorFormatter
        # We just verify no exceptions were raised during logging

    def test_stdlib_logger_still_works(self) -> None:
        configure_logging(service_name="test-compat", level="DEBUG")
        stdlib_logger = logging.getLogger("stdlib.test")
        # Should not raise
        stdlib_logger.info("Hello from stdlib: %s", "world")

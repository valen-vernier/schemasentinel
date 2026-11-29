"""Tests for structured JSON logging."""

from __future__ import annotations

import json
import logging

from app.core.logging import JsonFormatter, configure_logging, get_logger


def test_json_formatter_includes_extras() -> None:
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello", (), None)
    record.extra = {"scan_id": "abc"}
    payload = json.loads(JsonFormatter().format(record))
    assert payload["event"] == "hello"
    assert payload["logger"] == "test"
    assert payload["scan_id"] == "abc"


def test_configure_logging() -> None:
    configure_logging("DEBUG")
    logger = get_logger("schemasentinel.test")
    assert logger.isEnabledFor(logging.DEBUG)

"""Tests for CLI DSN parsing and command registration."""

from __future__ import annotations

from typer.testing import CliRunner

from app.cli.main import _parse_dsn, app

runner = CliRunner()


def test_parse_dsn_extracts_connection_fields() -> None:
    parsed = _parse_dsn("postgresql://reader:p%40ss@db.example:6543/audit", None)
    assert parsed == ("postgres", "db.example", 6543, "audit", "reader", "p@ss")


def test_cli_help_lists_scan_command() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "scan" in result.stdout

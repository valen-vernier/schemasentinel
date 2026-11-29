"""Connector factory."""

from __future__ import annotations

from app.connectors.base import ConnectionSpec, DatabaseConnector
from app.connectors.mysql import MySQLConnector
from app.connectors.postgres import PostgresConnector
from app.core.errors import AppError


def build_spec(
    *,
    engine: str,
    host: str,
    port: int,
    database: str,
    username: str,
    password: str,
    ssl_mode: str = "require",
    statement_timeout_ms: int = 5000,
    row_limit: int = 100,
) -> ConnectionSpec:
    """Build a validated connection specification."""
    if engine not in {"postgres", "mysql"}:
        raise AppError(422, "unsupported_engine", "Engine must be postgres or mysql.")
    return ConnectionSpec(
        engine=engine,
        host=host,
        port=port,
        database=database,
        username=username,
        password=password,
        ssl_mode=ssl_mode,
        statement_timeout_ms=statement_timeout_ms,
        row_limit=row_limit,
    )


def make_connector(spec: ConnectionSpec) -> DatabaseConnector:
    """Return the connector implementation for a specification."""
    if spec.engine == "postgres":
        return PostgresConnector(spec)
    if spec.engine == "mysql":
        return MySQLConnector(spec)
    raise AppError(422, "unsupported_engine", "Engine must be postgres or mysql.")

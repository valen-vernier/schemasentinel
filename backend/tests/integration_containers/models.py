"""Immutable bundles of connection specs and object names used by the container tests."""

from __future__ import annotations

from dataclasses import dataclass

from app.connectors.base import ConnectionSpec


@dataclass(frozen=True)
class PostgresResources:
    """Connection specs and object names provisioned in the Postgres container."""

    admin: ConnectionSpec
    read_only: ConnectionSpec
    creator: ConnectionSpec
    schema: str
    table: str


@dataclass(frozen=True)
class MySqlResources:
    """Connection specs and object names provisioned in the MySQL container."""

    owner: ConnectionSpec
    read_only: ConnectionSpec
    writer: ConnectionSpec
    database: str
    table: str

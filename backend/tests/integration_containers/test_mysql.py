"""Real Docker integration tests for the MySQL read-only connector."""

from __future__ import annotations

import pytest

from app.connectors.factory import make_connector
from app.core.errors import AppError

from .models import MySqlResources


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mysql_select_only_user_accepted(mysql_resources: MySqlResources) -> None:
    """A user granted only SELECT passes read-only verification."""
    connector = make_connector(mysql_resources.read_only)
    await connector.verify_read_only()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mysql_insert_create_user_rejected(mysql_resources: MySqlResources) -> None:
    """A user with INSERT and CREATE grants is rejected with role_not_read_only."""
    connector = make_connector(mysql_resources.writer)
    with pytest.raises(AppError) as exc_info:
        await connector.verify_read_only()
    assert exc_info.value.code == "role_not_read_only"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mysql_all_privileges_user_rejected(mysql_resources: MySqlResources) -> None:
    """The container owner with ALL PRIVILEGES is rejected with role_not_read_only."""
    connector = make_connector(mysql_resources.owner)
    with pytest.raises(AppError) as exc_info:
        await connector.verify_read_only()
    assert exc_info.value.code == "role_not_read_only"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_mysql_introspection_returns_created_table(mysql_resources: MySqlResources) -> None:
    """Schema introspection through the SELECT-only user returns the created table."""
    connector = make_connector(mysql_resources.read_only)
    snapshot = await connector.introspect_schema()
    key = f"{mysql_resources.database}.{mysql_resources.table}"
    assert key in snapshot.tables
    table = snapshot.tables[key]
    assert table.name == mysql_resources.table
    assert {column.name for column in table.columns} >= {"id", "label"}

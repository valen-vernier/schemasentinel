"""Real Docker integration tests for the PostgreSQL read-only connector."""

from __future__ import annotations

import pytest

from app.connectors.factory import make_connector
from app.core.errors import AppError

from .models import PostgresResources


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_read_only_role_accepted(postgres_resources: PostgresResources) -> None:
    """A login with only SELECT grants passes read-only verification."""
    connector = make_connector(postgres_resources.read_only)
    await connector.verify_read_only()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_superuser_rejected(postgres_resources: PostgresResources) -> None:
    """The container superuser is rejected with the role_not_read_only code."""
    connector = make_connector(postgres_resources.admin)
    with pytest.raises(AppError) as exc_info:
        await connector.verify_read_only()
    assert exc_info.value.code == "role_not_read_only"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_write_capable_role_rejected(postgres_resources: PostgresResources) -> None:
    """A non-superuser role holding CREATEDB is rejected with role_not_read_only."""
    connector = make_connector(postgres_resources.creator)
    with pytest.raises(AppError) as exc_info:
        await connector.verify_read_only()
    assert exc_info.value.code == "role_not_read_only"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_postgres_introspection_returns_created_table(postgres_resources: PostgresResources) -> None:
    """Schema introspection through the read-only role returns the created table."""
    connector = make_connector(postgres_resources.read_only)
    snapshot = await connector.introspect_schema()
    key = f"{postgres_resources.schema}.{postgres_resources.table}"
    assert key in snapshot.tables
    table = snapshot.tables[key]
    assert table.name == postgres_resources.table
    assert {column.name for column in table.columns} >= {"id", "label"}

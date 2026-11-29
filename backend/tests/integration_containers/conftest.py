"""Module-scoped Docker fixtures for the real connector integration tests."""

from __future__ import annotations

from collections.abc import Iterator

import psycopg
import pymysql
import pytest
from psycopg import sql
from pymysql.cursors import DictCursor
from testcontainers.community.mysql import MySqlContainer
from testcontainers.community.postgres import PostgresContainer

from app.connectors.base import ConnectionSpec
from app.connectors.factory import build_spec

from .models import MySqlResources, PostgresResources

POSTGRES_IMAGE = "postgres:16-alpine"
POSTGRES_PORT = 5432
POSTGRES_ADMIN_USER = "sentinel_admin"
POSTGRES_ADMIN_PASSWORD = "throwaway-admin-password"
POSTGRES_DB = "sentinel_integration"
POSTGRES_RO_USER = "sentinel_ro"
POSTGRES_RO_PASSWORD = "throwaway-ro-password"
POSTGRES_CREATOR_USER = "sentinel_creator"
POSTGRES_CREATOR_PASSWORD = "throwaway-creator-password"
POSTGRES_SCHEMA = "public"
POSTGRES_TABLE = "integration_widgets"

MYSQL_IMAGE = "mysql:8.0"
MYSQL_PORT = 3306
MYSQL_ROOT_PASSWORD = "throwaway-root-password"
MYSQL_DATABASE = "sentinel_integration"
MYSQL_OWNER_USER = "sentinel_owner"
MYSQL_OWNER_PASSWORD = "throwaway-owner-password"
MYSQL_RO_USER = "sentinel_ro"
MYSQL_RO_PASSWORD = "throwaway-ro-password"
MYSQL_WRITER_USER = "sentinel_writer"
MYSQL_WRITER_PASSWORD = "throwaway-writer-password"
MYSQL_TABLE = "integration_widgets"


def pytest_configure(config: pytest.Config) -> None:
    """Register the integration marker without changing project configuration."""
    config.addinivalue_line("markers", "integration: requires Docker and real database containers")


def _postgres_spec(container: PostgresContainer, username: str, password: str) -> ConnectionSpec:
    """Build a disabled-SSL connection spec for the mapped Postgres port."""
    return build_spec(
        engine="postgres",
        host=container.get_container_host_ip(),
        port=container.get_exposed_port(POSTGRES_PORT),
        database=container.dbname,
        username=username,
        password=password,
        ssl_mode="disable",
    )


def _mysql_spec(container: MySqlContainer, username: str, password: str) -> ConnectionSpec:
    """Build a disabled-SSL connection spec for the mapped MySQL port."""
    return build_spec(
        engine="mysql",
        host=container.get_container_host_ip(),
        port=container.get_exposed_port(MYSQL_PORT),
        database=container.dbname,
        username=username,
        password=password,
        ssl_mode="disable",
    )


def _provision_postgres(container: PostgresContainer) -> None:
    """Create one table, a SELECT-only role and a non-superuser role with CREATEDB."""
    with (
        psycopg.connect(
            host=container.get_container_host_ip(),
            port=container.get_exposed_port(POSTGRES_PORT),
            dbname=container.dbname,
            user=container.username,
            password=container.password,
            sslmode="disable",
        ) as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute(
            sql.SQL("CREATE TABLE {}.{} (id integer PRIMARY KEY, label text NOT NULL)").format(
                sql.Identifier(POSTGRES_SCHEMA), sql.Identifier(POSTGRES_TABLE)
            )
        )
        cursor.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE").format(
                sql.Identifier(POSTGRES_RO_USER), sql.Literal(POSTGRES_RO_PASSWORD)
            )
        )
        cursor.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER CREATEDB NOCREATEROLE").format(
                sql.Identifier(POSTGRES_CREATOR_USER), sql.Literal(POSTGRES_CREATOR_PASSWORD)
            )
        )
        for role in (POSTGRES_RO_USER, POSTGRES_CREATOR_USER):
            cursor.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(container.dbname), sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(POSTGRES_SCHEMA), sql.Identifier(role))
            )
        cursor.execute(
            sql.SQL("GRANT SELECT ON {}.{} TO {}").format(
                sql.Identifier(POSTGRES_SCHEMA),
                sql.Identifier(POSTGRES_TABLE),
                sql.Identifier(POSTGRES_RO_USER),
            )
        )


def _provision_mysql(container: MySqlContainer) -> None:
    """Create one table, a SELECT-only user and a user with INSERT and CREATE grants."""
    connection = pymysql.connect(
        host=container.get_container_host_ip(),
        port=container.get_exposed_port(MYSQL_PORT),
        user="root",
        password=MYSQL_ROOT_PASSWORD,
        database=container.dbname,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True,
    )
    with connection, connection.cursor() as cursor:
        cursor.execute(f"CREATE TABLE `{MYSQL_TABLE}` (id INT PRIMARY KEY, label VARCHAR(64) NOT NULL)")
        cursor.execute(f"CREATE USER '{MYSQL_RO_USER}'@'%' IDENTIFIED BY '{MYSQL_RO_PASSWORD}'")
        cursor.execute(f"GRANT SELECT ON `{container.dbname}`.* TO '{MYSQL_RO_USER}'@'%'")
        cursor.execute(f"CREATE USER '{MYSQL_WRITER_USER}'@'%' IDENTIFIED BY '{MYSQL_WRITER_PASSWORD}'")
        cursor.execute(f"GRANT SELECT, INSERT, CREATE ON `{container.dbname}`.* TO '{MYSQL_WRITER_USER}'@'%'")


@pytest.fixture(scope="module")
def postgres_container() -> Iterator[PostgresContainer]:
    """Start one Postgres container for the whole module."""
    with PostgresContainer(
        image=POSTGRES_IMAGE,
        username=POSTGRES_ADMIN_USER,
        password=POSTGRES_ADMIN_PASSWORD,
        dbname=POSTGRES_DB,
        driver=None,
    ) as container:
        yield container


@pytest.fixture(scope="module")
def postgres_resources(postgres_container: PostgresContainer) -> PostgresResources:
    """Provision roles and return connection specs for the running Postgres container."""
    _provision_postgres(postgres_container)
    return PostgresResources(
        admin=_postgres_spec(postgres_container, POSTGRES_ADMIN_USER, POSTGRES_ADMIN_PASSWORD),
        read_only=_postgres_spec(postgres_container, POSTGRES_RO_USER, POSTGRES_RO_PASSWORD),
        creator=_postgres_spec(postgres_container, POSTGRES_CREATOR_USER, POSTGRES_CREATOR_PASSWORD),
        schema=POSTGRES_SCHEMA,
        table=POSTGRES_TABLE,
    )


@pytest.fixture(scope="module")
def mysql_container() -> Iterator[MySqlContainer]:
    """Start one MySQL container for the whole module."""
    with MySqlContainer(
        image=MYSQL_IMAGE,
        username=MYSQL_OWNER_USER,
        password=MYSQL_OWNER_PASSWORD,
        root_password=MYSQL_ROOT_PASSWORD,
        dbname=MYSQL_DATABASE,
        dialect="pymysql",
    ) as container:
        yield container


@pytest.fixture(scope="module")
def mysql_resources(mysql_container: MySqlContainer) -> MySqlResources:
    """Provision users and return connection specs for the running MySQL container."""
    _provision_mysql(mysql_container)
    return MySqlResources(
        owner=_mysql_spec(mysql_container, MYSQL_OWNER_USER, MYSQL_OWNER_PASSWORD),
        read_only=_mysql_spec(mysql_container, MYSQL_RO_USER, MYSQL_RO_PASSWORD),
        writer=_mysql_spec(mysql_container, MYSQL_WRITER_USER, MYSQL_WRITER_PASSWORD),
        database=MYSQL_DATABASE,
        table=MYSQL_TABLE,
    )

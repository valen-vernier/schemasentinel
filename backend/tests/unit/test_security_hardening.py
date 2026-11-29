"""Focused regression tests for backend security hardening claims."""

from __future__ import annotations

import json
import logging
import socket
from dataclasses import asdict
from typing import Any

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.connectors.base import ConnectionSpec
from app.connectors.mysql import MySQLConnector
from app.connectors.postgres import PostgresConnector
from app.core.config import Settings
from app.core.crypto import KeyRing
from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.net import validate_target_host
from app.models.connection import Connection
from app.models.identity import Organization, User
from app.models.scan import Finding, Scan, Snapshot
from app.services.sampling import summarize_sample

_POSTGRES_SPEC = ConnectionSpec(
    engine="postgres",
    host="localhost",
    port=5432,
    database="demo",
    username="scanner",
    password="not-used",
)
_MYSQL_SPEC = ConnectionSpec(
    engine="mysql",
    host="localhost",
    port=3306,
    database="demo",
    username="scanner",
    password="not-used",
)


class _RoleCursor:
    """Minimal cursor that returns a canned role row."""

    def __init__(self, row: dict[str, object]) -> None:
        self._row = row

    async def fetchone(self) -> dict[str, object] | None:
        """Return the canned role row."""
        return self._row


class _RoleConnection:
    """Minimal async connection used by the read-only verification path."""

    def __init__(self, *, write_capable: bool) -> None:
        self._write_capable = write_capable

    async def __aenter__(self) -> _RoleConnection:
        """Enter the fake connection context."""
        return self

    async def __aexit__(self, *_args: object) -> None:
        """Exit the fake connection context."""
        return None

    async def execute(self, statement: object, params: object = None) -> _RoleCursor:
        """Return the canned PostgreSQL role row."""
        assert "rolsuper" in str(statement)
        assert params is None
        return _RoleCursor(
            {
                "role": "scanner_rw" if self._write_capable else "scanner_ro",
                "rolsuper": self._write_capable,
                "rolcreatedb": self._write_capable,
                "rolcreaterole": self._write_capable,
                "read_only": "on",
            }
        )


class _MySQLConnector(MySQLConnector):
    """MySQL connector whose query results are canned in memory."""

    def __init__(self, spec: ConnectionSpec, *, grants: str) -> None:
        super().__init__(spec)
        self._grants = grants

    async def _query(self, statement: str, params: tuple[object, ...] = ()) -> list[dict[str, Any]]:
        """Return canned grant and read-only session rows."""
        text = statement.upper()
        if "SHOW GRANTS" in text:
            return [{"Grants for scanner": self._grants}]
        if "TRANSACTION_READ_ONLY" in text:
            return [{"transaction_read_only": 1}]
        return []


def _row_payload(row: object) -> dict[str, object]:
    """Return a JSON-ready mapping of all mapped columns of *row*."""
    return {column.key: getattr(row, column.key) for column in inspect(row).mapper.column_attrs}


def _address_info(address: str) -> list[tuple[int, int, int, str, tuple[str, int]]]:
    """Build a getaddrinfo-shaped result for one literal address."""
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 0))]


@pytest.mark.asyncio
async def test_postgres_write_role_rejected_and_read_only_role_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject write-capable PostgreSQL roles while accepting read-only roles."""

    async def writable_connect(_self: PostgresConnector) -> _RoleConnection:
        """Return a fake connection for a write-capable role."""
        return _RoleConnection(write_capable=True)

    monkeypatch.setattr(PostgresConnector, "_connect", writable_connect)
    with pytest.raises(AppError) as exc:
        await PostgresConnector(_POSTGRES_SPEC).verify_read_only()
    assert exc.value.code == "role_not_read_only"
    assert exc.value.status == 403

    async def read_only_connect(_self: PostgresConnector) -> _RoleConnection:
        """Return a fake connection for a read-only role."""
        return _RoleConnection(write_capable=False)

    monkeypatch.setattr(PostgresConnector, "_connect", read_only_connect)
    await PostgresConnector(_POSTGRES_SPEC).verify_read_only()


@pytest.mark.asyncio
async def test_mysql_write_user_rejected_and_select_only_user_accepted() -> None:
    """Reject MySQL users with write grants while accepting SELECT-only grants."""
    writable = _MySQLConnector(_MYSQL_SPEC, grants="GRANT INSERT, UPDATE ON demo.* TO 'scanner'")
    with pytest.raises(AppError) as exc:
        await writable.verify_read_only()
    assert exc.value.code == "role_not_read_only"
    assert exc.value.status == 403

    read_only = _MySQLConnector(_MYSQL_SPEC, grants="GRANT SELECT ON demo.* TO 'scanner'")
    await read_only.verify_read_only()


@pytest.mark.asyncio
async def test_sampled_pii_never_reaches_finding_snapshot_or_logs(
    session_factory: async_sessionmaker[AsyncSession],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Keep raw sampled PII out of masks, persisted rows and emitted logs."""
    raw_values = (
        "juan.perez@example.com",
        "maria.gomez@example.org",
        "4111111111111111",
        "30123456",
    )
    rows: list[dict[str, Any]] = [{"value": value} for value in raw_values]
    rows.append({"value": None})
    stats = summarize_sample(rows, schema="public", table="customers", column="pii", limit=100)

    masked_text = str(stats)
    for raw_value in raw_values:
        assert raw_value not in masked_text
    assert stats.pattern_counts.get("email") == 2
    assert stats.pattern_counts.get("credit_card_luhn") == 1
    assert stats.pattern_counts.get("dni") == 1

    stats_json: dict[str, object] = asdict(stats)
    async with session_factory() as session:
        organization = Organization(name="Security Org", slug="security-hardening")
        user = User(email="scanner@example.test", password_hash="hashed-password")
        session.add_all([organization, user])
        await session.flush()

        connection = Connection(
            org_id=organization.id,
            name="demo",
            engine="postgres",
            host="demo.example.test",
            port=5432,
            database_name="demo",
            username="scanner_ro",
            secret_envelope={"v": 1, "kid": "test", "data": "opaque"},
            created_by=user.id,
        )
        session.add(connection)
        await session.flush()

        scan = Scan(org_id=organization.id, connection_id=connection.id, status="done")
        snapshot = Snapshot(
            org_id=organization.id,
            connection_id=connection.id,
            schema_json={"engine": "postgres", "database": "demo", "sample": stats_json},
        )
        session.add_all([scan, snapshot])
        await session.flush()

        finding = Finding(
            scan_id=scan.id,
            rule_id="PII001",
            category="privacy",
            severity="high",
            object_ref="public.customers.pii",
            title="PII detected",
            description="Masked sample evidence only.",
            evidence={"sample": stats_json},
            recommendation="Restrict access to the column.",
        )
        session.add(finding)
        await session.commit()

        persisted_finding = (await session.scalars(select(Finding).where(Finding.id == finding.id))).one()
        persisted_snapshot = (await session.scalars(select(Snapshot).where(Snapshot.id == snapshot.id))).one()
        assert persisted_finding.evidence["sample"] == stats_json
        assert persisted_snapshot.schema_json["sample"] == stats_json

        serialized_rows = [
            json.dumps(_row_payload(row), default=str, sort_keys=True)
            for row in (persisted_finding, persisted_snapshot)
        ]
        for serialized_row in serialized_rows:
            for raw_value in raw_values:
                assert raw_value not in serialized_row

    caplog.set_level(logging.INFO, logger=__name__)
    logger = get_logger(__name__)
    logger.info("persisted masked evidence %s", serialized_rows)
    for raw_value in raw_values:
        assert raw_value not in caplog.text


@pytest.mark.asyncio
async def test_ssrf_denylist_overrides_allowlist_and_explicit_allow_is_scoped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Block deny-listed hosts despite allow entries and allow only non-denied addresses."""
    addresses = {
        "localhost.local": "127.0.0.1",
        "metadata.local": "169.254.169.254",
        "metrics.internal": "10.1.2.3",
        "public.example.test": "203.0.113.10",
    }

    def fake_getaddrinfo(host: str, port: int | str | None) -> list[tuple[int, int, int, str, tuple[str, int]]]:
        """Resolve test hostnames from a fixed mapping."""
        return _address_info(addresses[host])

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    settings = Settings(
        target_host_allowlist=(
            "localhost.local,metadata.local,127.0.0.1,169.254.169.254,"
            "metrics.internal,10.1.2.3,public.example.test,203.0.113.10"
        ),
        target_host_denylist="127.0.0.1,169.254.169.254",
    )

    for hostname in ("localhost.local", "metadata.local"):
        with pytest.raises(AppError) as exc:
            await validate_target_host(hostname, settings)
        assert exc.value.code == "host_not_allowed"
        assert exc.value.status == 403

    metrics = await validate_target_host("metrics.internal", settings)
    assert metrics.addresses == ("10.1.2.3",)
    public_host = await validate_target_host("public.example.test", settings)
    assert public_host.addresses == ("203.0.113.10",)

    restricted = Settings(target_host_allowlist="10.1.2.3", target_host_denylist="169.254.169.254")
    with pytest.raises(AppError) as exc:
        await validate_target_host("public.example.test", restricted)
    assert exc.value.code == "host_not_allowed"
    assert exc.value.status == 403


def test_fernet_key_rotation_preserves_plaintext_and_revokes_old_key() -> None:
    """Rotate Fernet keys by decrypting an old envelope and re-encrypting it with the new active key."""
    old_key = Fernet.generate_key().decode("ascii")
    new_key = Fernet.generate_key().decode("ascii")
    old_envelope = KeyRing(Settings(fernet_keys=f"v1:{old_key}")).encrypt("connection-password")
    assert old_envelope["kid"] == "v1"
    assert "connection-password" not in str(old_envelope)

    rotated_keyring = KeyRing(Settings(fernet_keys=f"v2:{new_key},v1:{old_key}"))
    plaintext = rotated_keyring.decrypt(old_envelope)
    assert plaintext == "connection-password"
    rotated_envelope = rotated_keyring.encrypt(plaintext)
    assert rotated_envelope["kid"] == "v2"
    assert rotated_keyring.decrypt(rotated_envelope) == plaintext

    new_only = KeyRing(Settings(fernet_keys=f"v2:{new_key}"))
    with pytest.raises(AppError) as exc:
        new_only.decrypt(old_envelope)
    assert exc.value.code == "key_unavailable"
    assert exc.value.status == 409
    assert new_only.decrypt(rotated_envelope) == plaintext

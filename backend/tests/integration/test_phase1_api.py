"""HTTP-level tests for Phase 1 identity and connection endpoints."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import hash_password
from app.models.identity import Membership, User


async def register(client: AsyncClient, email: str = "owner@example.com") -> dict[str, object]:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "a-very-secure-password",
            "full_name": "Owner",
            "organization_name": "Acme Analytics",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def login(client: AsyncClient, email: str = "owner@example.com") -> str:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password"})
    assert response.status_code == 200, response.text
    return str(response.json()["access_token"])


@pytest.mark.asyncio
async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_register_login_me_and_refresh(client: AsyncClient) -> None:
    user = await register(client)
    assert user["email"] == "owner@example.com"
    login_response = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "a-very-secure-password"},
    )
    tokens = login_response.json()
    assert tokens["token_type"] == "bearer"
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["memberships"][0]["role"] == "admin"
    refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh.status_code == 200
    assert refresh.json()["access_token"] != tokens["access_token"]


@pytest.mark.asyncio
async def test_problem_details_on_validation(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/register", json={"email": "bad"})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "validation_error"


@pytest.mark.asyncio
async def test_unauthorized_without_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_connection_crud_encrypts_password(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    await register(client)
    token = await login(client)
    headers = {"Authorization": f"Bearer {token}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    org_id = me.json()["memberships"][0]["organization"]["id"]
    response = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        headers=headers,
        json={
            "name": "Demo PG",
            "engine": "postgres",
            "host": "demo-postgres",
            "port": 5432,
            "database_name": "demo",
            "username": "demo_ro",
            "password": "super-secret-password",
        },
    )
    assert response.status_code == 201, response.text
    connection_id = response.json()["id"]
    assert "password" not in response.json()
    assert "super-secret-password" not in response.text

    async with session_factory() as session:
        from app.models.connection import Connection

        stored = await session.get(Connection, uuid.UUID(connection_id))
        assert stored is not None
        assert "super-secret-password" not in str(stored.secret_envelope)

    patched = await client.patch(
        f"/api/v1/connections/{connection_id}", headers=headers, json={"name": "Demo PG renamed"}
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Demo PG renamed"
    deleted = await client.delete(f"/api/v1/connections/{connection_id}", headers=headers)
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_organization_endpoints(client: AsyncClient) -> None:
    await register(client)
    token = await login(client)
    headers = {"Authorization": f"Bearer {token}"}
    listing = await client.get("/api/v1/organizations", headers=headers)
    assert listing.status_code == 200
    org_id = listing.json()[0]["id"]
    created = await client.post("/api/v1/organizations", headers=headers, json={"name": "Second Org"})
    assert created.status_code == 201
    assert created.json()["slug"] == "second-org"
    changed = await client.patch(
        f"/api/v1/organizations/{org_id}/members/{uuid.UUID(int=0)}",
        headers=headers,
        json={"role": "analyst"},
    )
    assert changed.status_code == 404


@pytest.mark.asyncio
async def test_failed_login_rate_limit(client: AsyncClient) -> None:
    await register(client)
    for _ in range(6):
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "wrong-password"},
        )
    assert response.status_code == 429
    assert response.json()["code"] == "too_many_attempts"


@pytest.mark.asyncio
async def test_viewer_cannot_create_connection(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    await register(client)
    await login(client)
    async with session_factory() as session:
        viewer = User(email="viewer@example.com", password_hash=hash_password("viewer-password"), full_name=None)
        session.add(viewer)
        await session.flush()
        membership = (await session.scalars(select(Membership).limit(1))).first()
        assert membership is not None
        session.add(Membership(org_id=membership.org_id, user_id=viewer.id, role="viewer"))
        await session.commit()
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@example.com", "password": "viewer-password"},
    )
    assert response.status_code == 200
    viewer_token = response.json()["access_token"]
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    me = await client.get("/api/v1/auth/me", headers=viewer_headers)
    org_id = me.json()["memberships"][0]["organization"]["id"]
    create = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        headers=viewer_headers,
        json={
            "name": "Nope",
            "engine": "mysql",
            "host": "demo-mysql",
            "port": 3306,
            "database_name": "demo",
            "username": "demo",
            "password": "pw",
        },
    )
    assert create.status_code == 403
    assert create.json()["code"] == "forbidden"

"""API tests for schedules and alert channels."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _register_and_connect(client: AsyncClient) -> tuple[dict[str, str], str, str]:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "governance-owner@example.com",
            "password": "StrongPass123!",
            "full_name": "Owner",
            "organization_name": "Governance Org",
        },
    )
    assert registered.status_code == 201
    logged_in = await client.post(
        "/api/v1/auth/login",
        json={"email": "governance-owner@example.com", "password": "StrongPass123!"},
    )
    assert logged_in.status_code == 200
    headers = {"Authorization": f"Bearer {logged_in.json()['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    org_id = me.json()["memberships"][0]["organization"]["id"]
    created = await client.post(
        f"/api/v1/organizations/{org_id}/connections",
        headers=headers,
        json={
            "name": "Demo",
            "engine": "postgres",
            "host": "127.0.0.1",
            "port": 5432,
            "database_name": "demo",
            "username": "demo_ro",
            "password": "pw",
        },
    )
    assert created.status_code == 201
    return headers, org_id, created.json()["id"]


@pytest.mark.asyncio
async def test_schedule_and_alert_lifecycle(client: AsyncClient) -> None:
    headers, org_id, connection_id = await _register_and_connect(client)

    created = await client.post(
        f"/api/v1/organizations/{org_id}/schedules",
        headers=headers,
        json={"connection_id": connection_id, "cron": "0 3 * * *", "alert_threshold": 20},
    )
    assert created.status_code == 201
    assert created.json()["enabled"] is True
    assert created.json()["next_run_at"] is not None
    schedule_id = created.json()["id"]

    listed = await client.get(f"/api/v1/organizations/{org_id}/schedules", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [schedule_id]

    updated = await client.patch(
        f"/api/v1/schedules/{schedule_id}",
        headers=headers,
        json={"cron": "*/15 * * * *", "enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json()["cron"] == "*/15 * * * *"
    assert updated.json()["enabled"] is False

    alert = await client.post(
        f"/api/v1/organizations/{org_id}/alerts",
        headers=headers,
        json={"channel": "webhook", "target": "https://hooks.example.com/schema", "schedule_id": schedule_id},
    )
    assert alert.status_code == 201
    alert_id = alert.json()["id"]
    alerts = await client.get(f"/api/v1/organizations/{org_id}/alerts", headers=headers)
    assert alerts.status_code == 200
    assert [item["id"] for item in alerts.json()] == [alert_id]

    alert_update = await client.patch(
        f"/api/v1/alerts/{alert_id}",
        headers=headers,
        json={"target": "https://hooks.example.com/updated", "enabled": False},
    )
    assert alert_update.status_code == 200
    assert alert_update.json()["enabled"] is False

    assert (await client.delete(f"/api/v1/alerts/{alert_id}", headers=headers)).status_code == 204
    assert (await client.delete(f"/api/v1/schedules/{schedule_id}", headers=headers)).status_code == 204

import os

import pytest
from sqlalchemy import update

from incident_platform.models import User

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="Database integration tests are disabled",
    ),
]

BASE_URL = "/api/v1/incidents"

PAYLOAD = {
    "title": "Production API outage",
    "description": "Production API is returning HTTP 503.",
    "severity": "P1",
}


async def create_incident(client, headers):
    response = await client.post(
        BASE_URL,
        json=PAYLOAD,
        headers=headers,
    )

    assert response.status_code == 201
    return response.json()["id"]


async def test_assign_and_unassign_engineer(rbac_context):
    client, _, users, headers = rbac_context

    incident_id = await create_incident(client, headers["reporter"])

    url = f"{BASE_URL}/{incident_id}/assignment"

    response = await client.patch(
        url,
        headers=headers["admin"],
        json={"assignee_id": users["engineer"]["id"]},
    )

    assert response.status_code == 200
    assert response.json()["assignee_id"] == (users["engineer"]["id"])

    response = await client.patch(
        f"{BASE_URL}/{incident_id}",
        headers=headers["engineer"],
        json={"severity": "P2"},
    )

    assert response.status_code == 200

    response = await client.patch(
        url,
        headers=headers["admin"],
        json={"assignee_id": None},
    )

    assert response.status_code == 200
    assert response.json()["assignee_id"] is None

    response = await client.patch(
        f"{BASE_URL}/{incident_id}",
        headers=headers["engineer"],
        json={"severity": "P3"},
    )

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["reporter", "engineer"])
async def test_non_admin_assignment_rejected(
    rbac_context,
    role,
):
    client, _, users, headers = rbac_context

    incident_id = await create_incident(client, headers["reporter"])

    response = await client.patch(
        f"{BASE_URL}/{incident_id}/assignment",
        headers=headers[role],
        json={"assignee_id": users["engineer"]["id"]},
    )

    assert response.status_code == 403


async def test_reporter_cannot_be_assignee(rbac_context):
    client, _, users, headers = rbac_context

    incident_id = await create_incident(client, headers["reporter"])

    response = await client.patch(
        f"{BASE_URL}/{incident_id}/assignment",
        headers=headers["admin"],
        json={"assignee_id": users["reporter"]["id"]},
    )

    assert response.status_code == 409


async def test_inactive_engineer_rejected(rbac_context):
    client, session_factory, users, headers = rbac_context

    incident_id = await create_incident(client, headers["reporter"])

    async with session_factory.begin() as session:
        await session.execute(
            update(User).where(User.email == users["engineer"]["email"]).values(is_active=False)
        )

    response = await client.patch(
        f"{BASE_URL}/{incident_id}/assignment",
        headers=headers["admin"],
        json={"assignee_id": users["engineer"]["id"]},
    )

    assert response.status_code == 409

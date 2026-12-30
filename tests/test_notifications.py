import os

import pytest

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="Database integration tests are disabled",
    ),
]

URL = "/api/v1/incidents"


async def create_incident(client, headers):

    response = await client.post(
        URL,
        headers=headers,
        json={
            "title": "Production API failure",
            "description": "Production API is unavailable.",
            "severity": "P1",
        },
    )

    assert response.status_code == 201

    return response.json()["id"]


async def test_assignment_notifications(
    rbac_context,
    incident_notifications,
):

    client, _, users, headers = rbac_context

    incident_id = await create_incident(
        client,
        headers["reporter"],
    )

    response = await client.patch(
        f"{URL}/{incident_id}/assignment",
        headers=headers["admin"],
        json={
            "assignee_id": users["engineer"]["id"],
        },
    )

    assert response.status_code == 200

    assert {message.recipient for message in incident_notifications} == {
        users["reporter"]["email"],
        users["engineer"]["email"],
    }


async def test_no_duplicate_assignment_notification(
    rbac_context,
    incident_notifications,
):

    client, _, users, headers = rbac_context

    incident_id = await create_incident(
        client,
        headers["reporter"],
    )

    url = f"{URL}/{incident_id}/assignment"

    payload = {
        "assignee_id": users["engineer"]["id"],
    }

    first = await client.patch(
        url,
        headers=headers["admin"],
        json=payload,
    )

    assert first.status_code == 200

    incident_notifications.clear()

    second = await client.patch(
        url,
        headers=headers["admin"],
        json=payload,
    )

    assert second.status_code == 200
    assert incident_notifications == []


async def test_status_notifications(
    rbac_context,
    incident_notifications,
):

    client, _, users, headers = rbac_context

    incident_id = await create_incident(
        client,
        headers["reporter"],
    )

    response = await client.patch(
        f"{URL}/{incident_id}/assignment",
        headers=headers["admin"],
        json={
            "assignee_id": users["engineer"]["id"],
        },
    )

    assert response.status_code == 200

    incident_notifications.clear()

    response = await client.patch(
        f"{URL}/{incident_id}/status",
        headers=headers["engineer"],
        json={
            "status": "ACKNOWLEDGED",
            "reason": "Engineer acknowledged the incident.",
        },
    )

    assert response.status_code == 200

    assert len(incident_notifications) == 1

    assert incident_notifications[0].recipient == (users["reporter"]["email"])


async def test_unauthorized_operation_sends_no_email(
    rbac_context,
    incident_notifications,
):

    client, _, users, headers = rbac_context

    incident_id = await create_incident(
        client,
        headers["reporter"],
    )

    response = await client.patch(
        f"{URL}/{incident_id}/assignment",
        headers=headers["reporter"],
        json={
            "assignee_id": users["engineer"]["id"],
        },
    )

    assert response.status_code == 403
    assert incident_notifications == []

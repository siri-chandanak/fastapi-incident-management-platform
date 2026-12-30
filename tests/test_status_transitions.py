import asyncio
import os

import pytest
import pytest_asyncio

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="Database integration tests are disabled",
    ),
]

BASE_URL = "/api/v1/incidents"


@pytest_asyncio.fixture
async def status_context(rbac_context):
    client, _, users, headers = rbac_context

    response = await client.post(
        BASE_URL,
        headers=headers["reporter"],
        json={
            "title": "Database outage",
            "description": "The database is unavailable.",
            "severity": "P1",
        },
    )

    assert response.status_code == 201
    incident_id = response.json()["id"]

    response = await client.patch(
        f"{BASE_URL}/{incident_id}/assignment",
        headers=headers["admin"],
        json={"assignee_id": users["engineer"]["id"]},
    )

    assert response.status_code == 200

    return client, incident_id, headers


async def transition(client, incident_id, headers, status):
    return await client.patch(
        f"{BASE_URL}/{incident_id}/status",
        headers=headers,
        json={
            "status": status,
            "reason": f"Transition to {status}",
        },
    )


async def test_complete_lifecycle(status_context):
    client, incident_id, headers = status_context

    for new_status in (
        "ACKNOWLEDGED",
        "IN_PROGRESS",
        "RESOLVED",
    ):
        response = await transition(
            client,
            incident_id,
            headers["engineer"],
            new_status,
        )

        assert response.status_code == 200
        assert response.json()["status"] == new_status

    response = await transition(
        client,
        incident_id,
        headers["engineer"],
        "CLOSED",
    )

    assert response.status_code == 403

    response = await transition(
        client,
        incident_id,
        headers["admin"],
        "CLOSED",
    )

    assert response.status_code == 200

    response = await client.get(
        f"{BASE_URL}/{incident_id}/history",
        headers=headers["reporter"],
    )

    assert response.status_code == 200

    assert [item["new_status"] for item in response.json()] == [
        "OPEN",
        "ACKNOWLEDGED",
        "IN_PROGRESS",
        "RESOLVED",
        "CLOSED",
    ]


@pytest.mark.parametrize(
    "new_status",
    ["OPEN", "RESOLVED", "CLOSED"],
)
async def test_invalid_transition(
    status_context,
    new_status,
):
    client, incident_id, headers = status_context

    response = await transition(
        client,
        incident_id,
        headers["admin"],
        new_status,
    )

    assert response.status_code == 409


async def test_reporter_cannot_change_status(status_context):
    client, incident_id, headers = status_context

    response = await transition(
        client,
        incident_id,
        headers["reporter"],
        "ACKNOWLEDGED",
    )

    assert response.status_code == 403


async def test_concurrent_duplicate_transition(status_context):
    client, incident_id, headers = status_context

    first, second = await asyncio.gather(
        transition(
            client,
            incident_id,
            headers["admin"],
            "ACKNOWLEDGED",
        ),
        transition(
            client,
            incident_id,
            headers["engineer"],
            "ACKNOWLEDGED",
        ),
    )

    assert sorted([first.status_code, second.status_code]) == [200, 409]

    history = await client.get(
        f"{BASE_URL}/{incident_id}/history",
        headers=headers["admin"],
    )

    assert history.status_code == 200
    assert len(history.json()) == 2

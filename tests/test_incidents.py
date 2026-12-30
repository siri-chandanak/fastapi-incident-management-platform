import os
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select, update

from incident_platform.core.enums import UserRole
from incident_platform.models import (
    Incident,
    StatusHistory,
    User,
)

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="PostgreSQL integration tests are disabled",
    ),
]


BASE_URL = "/api/v1/incidents"

VALID_INCIDENT = {
    "title": "Production API outage",
    "description": "Production API is returning HTTP 503.",
    "severity": "P1",
}

TEST_PASSWORD = "example-only-long-password"


@pytest_asyncio.fixture
async def incident_context(
    registration_context,
):

    client, session_factory, email = registration_context

    registration = await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Incident Test Administrator",
            "email": email,
            "password": TEST_PASSWORD,
        },
    )

    assert registration.status_code == 201

    user_id = UUID(registration.json()["id"])

    # Trusted test database setup.
    async with session_factory.begin() as session:
        await session.execute(
            update(User).where(User.id == user_id).values(role=UserRole.ADMINISTRATOR)
        )

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": TEST_PASSWORD,
        },
    )

    assert login.status_code == 200

    access_token = login.json()["access_token"]

    headers = {"Authorization": f"Bearer {access_token}"}

    return (
        client,
        session_factory,
        user_id,
        headers,
    )


async def create_test_incident(
    client,
    headers,
    payload=None,
):

    response = await client.post(
        BASE_URL,
        headers=headers,
        json=(VALID_INCIDENT if payload is None else payload),
    )

    assert response.status_code == 201

    return response.json()


async def test_create_incident(
    incident_context,
):

    client, session_factory, user_id, headers = incident_context

    incident = await create_test_incident(
        client,
        headers,
    )

    assert incident["title"] == VALID_INCIDENT["title"]
    assert incident["severity"] == "P1"
    assert incident["status"] == "OPEN"
    assert incident["reporter_id"] == str(user_id)
    assert incident["assignee_id"] is None

    incident_id = UUID(incident["id"])

    # Verify actual PostgreSQL persistence.
    async with session_factory() as session:
        stored_incident = await session.get(
            Incident,
            incident_id,
        )

        assert stored_incident is not None
        assert stored_incident.reporter_id == user_id
        assert stored_incident.deleted_at is None

        history = await session.scalar(
            select(StatusHistory).where(StatusHistory.incident_id == incident_id)
        )

        assert history is not None
        assert history.old_status is None
        assert history.new_status == "OPEN"
        assert history.changed_by == user_id


async def test_get_incident(
    incident_context,
):

    client, _, _, headers = incident_context

    incident = await create_test_incident(
        client,
        headers,
    )

    response = await client.get(
        f"{BASE_URL}/{incident['id']}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == incident["id"]


async def test_list_and_filter_incidents(
    incident_context,
):

    client, _, _, headers = incident_context

    critical = await create_test_incident(
        client,
        headers,
    )

    high = await create_test_incident(
        client,
        headers,
        {
            **VALID_INCIDENT,
            "severity": "P2",
        },
    )

    response = await client.get(
        BASE_URL,
        headers=headers,
        params={
            "severity": "P1",
            "status": "OPEN",
            "limit": 100,
        },
    )

    assert response.status_code == 200

    incidents = response.json()

    returned_ids = {incident["id"] for incident in incidents}

    assert critical["id"] in returned_ids
    assert high["id"] not in returned_ids

    assert all(
        incident["severity"] == "P1" and incident["status"] == "OPEN" for incident in incidents
    )


async def test_patch_incident(
    incident_context,
):

    client, _, _, headers = incident_context

    incident = await create_test_incident(
        client,
        headers,
    )

    response = await client.patch(
        f"{BASE_URL}/{incident['id']}",
        headers=headers,
        json={"severity": "P2"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["severity"] == "P2"
    assert data["title"] == incident["title"]
    assert data["description"] == incident["description"]
    assert data["status"] == "OPEN"


async def test_replace_incident(
    incident_context,
):

    client, _, _, headers = incident_context

    incident = await create_test_incident(
        client,
        headers,
    )

    response = await client.put(
        f"{BASE_URL}/{incident['id']}",
        headers=headers,
        json={
            "title": "Database connection failure",
            "description": "Database connections are failing.",
            "severity": "P2",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == incident["id"]
    assert data["title"] == "Database connection failure"
    assert data["severity"] == "P2"


async def test_delete_incident(
    incident_context,
):

    client, session_factory, _, headers = incident_context

    incident = await create_test_incident(
        client,
        headers,
    )

    url = f"{BASE_URL}/{incident['id']}"

    response = await client.delete(
        url,
        headers=headers,
    )

    assert response.status_code == 204
    assert response.content == b""

    response = await client.get(
        url,
        headers=headers,
    )

    assert response.status_code == 404

    response = await client.get(
        BASE_URL,
        headers=headers,
    )

    assert response.status_code == 200

    assert all(item["id"] != incident["id"] for item in response.json())

    # Verify the record was not physically deleted.
    async with session_factory() as session:
        stored = await session.get(
            Incident,
            UUID(incident["id"]),
        )

        assert stored is not None
        assert stored.deleted_at is not None

        history = await session.scalar(
            select(StatusHistory).where(StatusHistory.incident_id == UUID(incident["id"]))
        )

        assert history is not None


async def test_invalid_incident(
    incident_context,
):

    client, _, _, headers = incident_context

    response = await client.post(
        BASE_URL,
        headers=headers,
        json={
            "title": "API",
            "description": "Error",
            "severity": "P10",
        },
    )

    assert response.status_code == 422

    assert response.json()["error"]["code"] == ("VALIDATION_ERROR")


async def test_incident_not_found(
    incident_context,
):

    client, _, _, headers = incident_context

    response = await client.get(
        f"{BASE_URL}/{uuid4()}",
        headers=headers,
    )

    assert response.status_code == 404

    assert response.json()["error"]["code"] == ("RESOURCE_NOT_FOUND")


async def test_invalid_uuid(
    incident_context,
):

    client, _, _, headers = incident_context

    response = await client.get(
        f"{BASE_URL}/invalid-uuid",
        headers=headers,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"severity": "P10"},
        {"status": "CLOSED"},
    ],
)
async def test_invalid_incident_update(
    incident_context,
    payload,
):

    client, _, _, headers = incident_context

    incident = await create_test_incident(
        client,
        headers,
    )

    response = await client.patch(
        f"{BASE_URL}/{incident['id']}",
        headers=headers,
        json=payload,
    )

    assert response.status_code == 422


async def test_stable_pagination(
    incident_context,
):

    client, session_factory, user_id, headers = incident_context

    # A Reporter sees only their own test incidents.
    async with session_factory.begin() as session:
        await session.execute(update(User).where(User.id == user_id).values(role=UserRole.REPORTER))

    first_incident = await create_test_incident(
        client,
        headers,
    )

    second_incident = await create_test_incident(
        client,
        headers,
        {
            **VALID_INCIDENT,
            "title": "Kafka consumer lag",
        },
    )

    first_page = await client.get(
        BASE_URL,
        headers=headers,
        params={
            "limit": 1,
            "offset": 0,
        },
    )

    second_page = await client.get(
        BASE_URL,
        headers=headers,
        params={
            "limit": 1,
            "offset": 1,
        },
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    assert len(first_page.json()) == 1
    assert len(second_page.json()) == 1

    expected_order = sorted(
        [first_incident, second_incident],
        key=lambda item: (
            item["created_at"],
            item["id"],
        ),
        reverse=True,
    )

    assert [
        first_page.json()[0]["id"],
        second_page.json()[0]["id"],
    ] == [incident["id"] for incident in expected_order]


async def test_missing_authentication(
    registration_context,
):

    client, _, _ = registration_context

    response = await client.get(BASE_URL)

    assert response.status_code == 401

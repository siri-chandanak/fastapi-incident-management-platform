from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from incident_platform.api.dependencies import get_current_user
from incident_platform.core.enums import UserRole
from incident_platform.main import create_app
from incident_platform.models import User

BASE_URL = "/api/v1/incidents"

VALID_INCIDENT = {
    "title": "Production API outage",
    "description": "Production API is returning HTTP 503.",
    "severity": "P1",
}


@pytest.fixture
def client():

    app = create_app()

    administrator = User(
        id=uuid4(),
        role=UserRole.ADMINISTRATOR,
        is_active=True,
    )

    app.dependency_overrides[get_current_user] = lambda: administrator

    try:
        with TestClient(app) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.clear()


def create_test_incident(client):
    response = client.post(
        BASE_URL,
        json=VALID_INCIDENT,
    )

    assert response.status_code == 201

    return response.json()


def test_create_incident(client):
    incident = create_test_incident(client)

    assert incident["title"] == VALID_INCIDENT["title"]
    assert incident["severity"] == "P1"
    assert incident["status"] == "OPEN"
    assert "id" in incident
    assert "created_at" in incident


def test_get_incident(client):
    incident = create_test_incident(client)

    response = client.get(f"{BASE_URL}/{incident['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == incident["id"]


def test_list_and_filter_incidents(client):
    create_test_incident(client)

    client.post(
        BASE_URL,
        json={
            **VALID_INCIDENT,
            "severity": "P2",
        },
    )

    response = client.get(
        BASE_URL,
        params={
            "severity": "P1",
            "status": "OPEN",
            "limit": 10,
        },
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["severity"] == "P1"


def test_patch_incident(client):
    incident = create_test_incident(client)

    response = client.patch(
        f"{BASE_URL}/{incident['id']}",
        json={"severity": "P2"},
    )

    assert response.status_code == 200
    assert response.json()["severity"] == "P2"
    assert response.json()["title"] == incident["title"]


def test_replace_incident(client):
    incident = create_test_incident(client)

    response = client.put(
        f"{BASE_URL}/{incident['id']}",
        json={
            "title": "Database connection failure",
            "description": "Database connections are failing.",
            "severity": "P2",
        },
    )

    assert response.status_code == 200
    assert response.json()["title"] == ("Database connection failure")

    assert response.json()["id"] == incident["id"]


def test_delete_incident(client):
    incident = create_test_incident(client)

    url = f"{BASE_URL}/{incident['id']}"

    response = client.delete(url)

    assert response.status_code == 204
    assert response.content == b""

    response = client.get(url)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == ("RESOURCE_NOT_FOUND")


def test_invalid_incident(client):
    response = client.post(
        BASE_URL,
        json={
            "title": "API",
            "description": "Error",
            "severity": "P10",
        },
    )

    assert response.status_code == 422

    assert response.json()["error"]["code"] == ("VALIDATION_ERROR")


def test_incident_not_found(client):
    response = client.get(f"{BASE_URL}/{uuid4()}")

    assert response.status_code == 404

    assert response.json()["error"]["code"] == ("RESOURCE_NOT_FOUND")


def test_invalid_uuid(client):
    response = client.get(f"{BASE_URL}/invalid-uuid")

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
def test_invalid_incident_update(client, payload):
    incident = create_test_incident(client)

    response = client.patch(
        f"{BASE_URL}/{incident['id']}",
        json=payload,
    )

    assert response.status_code == 422

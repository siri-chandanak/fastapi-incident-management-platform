from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from incident_platform.api.v1.endpoints import health
from incident_platform.main import create_app


def test_database_ready(monkeypatch):

    database_check = AsyncMock(return_value=None)

    monkeypatch.setattr(
        health,
        "check_database",
        database_check,
    )

    with TestClient(create_app()) as client:
        response = client.get("/health/ready")

        assert response.status_code == 200

        assert response.json() == {
            "status": "ready",
            "database": "available",
        }

    database_check.assert_awaited_once()


def test_database_unavailable(monkeypatch):

    database_check = AsyncMock(
        side_effect=ConnectionError(
            "Database connection failed"
        )
    )

    monkeypatch.setattr(
        health,
        "check_database",
        database_check,
    )

    with TestClient(create_app()) as client:
        response = client.get("/health/ready")

        assert response.status_code == 503

        assert response.json() == {
            "status": "not_ready",
            "database": "unavailable",
        }


def test_database_timeout(monkeypatch):

    monkeypatch.setattr(
        health,
        "check_database",
        AsyncMock(side_effect=TimeoutError),
    )

    with TestClient(create_app()) as client:
        response = client.get("/health/ready")

        assert response.status_code == 503


def test_liveness_when_database_unavailable(
    monkeypatch,
):

    database_check = AsyncMock(
        side_effect=ConnectionError
    )

    monkeypatch.setattr(
        health,
        "check_database",
        database_check,
    )

    with TestClient(create_app()) as client:
        response = client.get("/health/live")

        assert response.status_code == 200

        assert response.json() == {
            "status": "alive",
        }

    database_check.assert_not_awaited()
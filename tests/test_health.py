from fastapi.testclient import TestClient

from incident_platform.main import create_app


def test_liveness():
    with TestClient(create_app()) as client:
        response = client.get("/health/live")

        assert response.status_code == 200
        assert response.json() == {"status": "alive"}


def test_unknown_endpoint():
    with TestClient(create_app()) as client:
        response = client.get("/unknown")

        assert response.status_code == 404

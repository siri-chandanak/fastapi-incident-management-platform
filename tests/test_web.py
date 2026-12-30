import pytest
from fastapi.testclient import TestClient

from incident_platform.main import create_app


@pytest.mark.parametrize(
    "path,expected_text",
    [
        ("/login", "Sign in"),
        ("/register", "Create account"),
        ("/forgot-password", "Forgot password"),
        ("/reset-password", "Reset password"),
        ("/dashboard", "Incident dashboard"),
    ],
)
def test_frontend_pages(path, expected_text):

    with TestClient(create_app()) as client:
        response = client.get(path)

        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert expected_text in response.text
        assert response.headers["cache-control"] == "no-store"
        assert "content-security-policy" in response.headers


@pytest.mark.parametrize(
    "path",
    [
        "/static/app.css",
        "/static/api.js",
        "/static/auth.js",
        "/static/dashboard.js",
    ],
)
def test_static_assets(path):

    with TestClient(create_app()) as client:
        response = client.get(path)

        assert response.status_code == 200
        assert response.content


def test_home_redirect():

    with TestClient(create_app()) as client:
        response = client.get(
            "/",
            follow_redirects=False,
        )

        assert response.status_code == 303
        assert response.headers["location"] == "/dashboard"

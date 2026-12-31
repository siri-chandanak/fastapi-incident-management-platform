import os
import re

from io import BytesIO
from urllib.parse import urlparse
from uuid import uuid4

import pytest

from PIL import Image
from playwright.sync_api import Page, expect


pytestmark = pytest.mark.skipif(
    os.getenv("INCIDENT_RUN_BROWSER_TESTS") != "1",
    reason="Browser tests are disabled",
)

BASE_URL = os.getenv(
    "INCIDENT_E2E_BASE_URL",
    "http://127.0.0.1:8000",
).rstrip("/")

PASSWORD = "Browser-test-password-2026!"


def register_user(page: Page):

    email = f"browser-{uuid4().hex}@example.com"

    response = page.request.post(
        f"{BASE_URL}/api/v1/auth/register",
        data={
            "name": "Browser Test User",
            "email": email,
            "password": PASSWORD,
        },
    )

    assert response.ok

    return email


def login_api(page: Page, email: str):

    response = page.request.post(
        f"{BASE_URL}/api/v1/auth/login",
        data={
            "email": email,
            "password": PASSWORD,
        },
    )

    assert response.ok

    return {"Authorization": (f"Bearer {response.json()['access_token']}")}


def test_authenticated_incident_workflow(page: Page):

    # Prevent accidental execution against a live public site.

    assert urlparse(BASE_URL).hostname in {
        "localhost",
        "127.0.0.1",
    }

    first_email = register_user(page)
    second_email = register_user(page)

    # Authenticate through the actual browser.

    page.goto(f"{BASE_URL}/login")

    page.locator('input[name="email"]').fill(first_email)

    page.locator('input[name="password"]').fill(PASSWORD)

    page.locator('form button[type="submit"]').click()

    expect(page).to_have_url(re.compile(r"/dashboard/?$"))

    title = f"Browser outage {uuid4().hex[:8]}"

    # Create an incident through the dashboard.

    page.locator("#incident-title").fill(title)

    page.locator("#incident-description").fill("Production API returning HTTP 503 errors.")

    page.locator("#incident-severity").select_option("P1")

    page.locator("#create-incident-button").click()

    incident_link = page.locator("#incident-rows").get_by_role(
        "link",
        name=title,
        exact=True,
    )

    expect(incident_link).to_be_visible()

    incident_link.click()

    expect(page).to_have_url(re.compile(r"/incidents/[0-9a-f-]{36}/?$"))

    incident_id = page.url.rstrip("/").split("/")[-1]

    # Authenticate both users for API verification.

    first_headers = login_api(page, first_email)

    second_headers = login_api(page, second_email)

    incident_url = f"{BASE_URL}/api/v1/incidents/{incident_id}"

    response = page.request.get(
        incident_url,
        headers=first_headers,
    )

    assert response.status == 200

    assert response.json()["title"] == title

    # The other reporter cannot view or edit the incident.

    response = page.request.get(
        incident_url,
        headers=second_headers,
    )

    assert response.status in {403, 404}

    response = page.request.patch(
        incident_url,
        headers=second_headers,
        data={"title": "Unauthorized modification"},
    )

    assert response.status in {403, 404}

    # Generate a valid screenshot using Pillow.

    image_buffer = BytesIO()

    Image.new(
        "RGB",
        (320, 200),
        color="navy",
    ).save(
        image_buffer,
        format="PNG",
    )

    response = page.request.post(
        f"{incident_url}/attachments",
        headers=first_headers,
        multipart={
            "file": {
                "name": "test-screenshot.png",
                "mimeType": "image/png",
                "buffer": image_buffer.getvalue(),
            },
        },
    )

    assert response.ok

    attachment_id = response.json()["id"]

    # Verify attachment download.

    download_url = f"{incident_url}/attachments/{attachment_id}/download"

    response = page.request.get(
        download_url,
        headers=first_headers,
    )

    assert response.status == 200

    with Image.open(BytesIO(response.body())) as downloaded_image:
        assert downloaded_image.size == (320, 200)

    # Unauthorized attachment access must be rejected.

    response = page.request.get(
        download_url,
        headers=second_headers,
    )

    assert response.status in {403, 404}

    # Create another incident for pagination verification.

    response = page.request.post(
        f"{BASE_URL}/api/v1/incidents",
        headers=first_headers,
        data={
            "title": "Second browser test incident",
            "description": "Testing pagination",
            "severity": "P3",
        },
    )

    assert response.ok

    response = page.request.get(
        f"{BASE_URL}/api/v1/incidents?limit=1",
        headers=first_headers,
    )

    assert response.status == 200

    assert len(response.json()) == 1

    assert response.headers["x-has-more"].lower() in {"true", "1"}

    first_id = response.json()[0]["id"]

    next_offset = response.headers["x-next-offset"]

    response = page.request.get(
        (f"{BASE_URL}/api/v1/incidents?limit=1&offset={next_offset}"),
        headers=first_headers,
    )

    assert response.status == 200

    assert len(response.json()) == 1

    assert response.json()[0]["id"] != first_id

    # A second user can create and update their own incident.

    response = page.request.post(
        f"{BASE_URL}/api/v1/incidents",
        headers=second_headers,
        data={
            "title": "Second reporter incident",
            "description": "Ownership verification",
            "severity": "P3",
        },
    )

    assert response.ok

    second_incident_id = response.json()["id"]

    response = page.request.patch(
        (f"{BASE_URL}/api/v1/incidents/{second_incident_id}"),
        headers=second_headers,
        data={
            "title": "Updated reporter incident",
        },
    )

    assert response.status == 200

    assert response.json()["title"] == "Updated reporter incident"

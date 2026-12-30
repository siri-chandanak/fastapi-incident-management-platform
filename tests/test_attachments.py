import os
from io import BytesIO

import pytest
import pytest_asyncio
from PIL import Image

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="Database integration tests are disabled",
    ),
]

BASE_URL = "/api/v1/incidents"


def create_png() -> bytes:
    output = BytesIO()

    with Image.new(
        "RGB",
        (100, 100),
        color="blue",
    ) as image:
        image.save(output, format="PNG")

    return output.getvalue()


async def create_incident(client, headers):
    response = await client.post(
        BASE_URL,
        headers=headers,
        json={
            "title": "Production API outage",
            "description": "Production API is returning errors.",
            "severity": "P1",
        },
    )

    assert response.status_code == 201

    return response.json()["id"]


@pytest_asyncio.fixture
async def attachment_context(rbac_context):
    client, _, users, headers = rbac_context

    incident_id = await create_incident(
        client,
        headers["reporter"],
    )

    url = f"{BASE_URL}/{incident_id}/attachments"

    return client, url, users, headers


async def test_upload_and_download(attachment_context):
    client, url, users, headers = attachment_context

    response = await client.post(
        url,
        headers=headers["reporter"],
        files={
            "file": (
                "screenshot.png",
                create_png(),
                "image/png",
            )
        },
    )

    assert response.status_code == 201

    attachment = response.json()

    assert attachment["content_type"] == "image/png"
    assert attachment["uploaded_by"] == users["reporter"]["id"]
    assert attachment["size_bytes"] > 0
    assert "object_key" not in attachment

    response = await client.get(
        url,
        headers=headers["reporter"],
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    response = await client.get(
        f"{url}/{attachment['id']}/download",
        headers=headers["reporter"],
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"

    assert len(response.content) == attachment["size_bytes"]

    with Image.open(BytesIO(response.content)) as image:
        assert image.format == "PNG"
        assert image.size == (100, 100)


@pytest.mark.parametrize(
    "case,expected_status",
    [
        ("fake_image", 400),
        ("mime_mismatch", 415),
        ("unsupported_type", 415),
    ],
)
async def test_invalid_attachments(
    attachment_context,
    case,
    expected_status,
):
    client, url, _, headers = attachment_context

    if case == "fake_image":
        file = (
            "screenshot.png",
            b"not an actual image",
            "image/png",
        )

    elif case == "mime_mismatch":
        file = (
            "screenshot.jpg",
            create_png(),
            "image/jpeg",
        )

    else:
        file = (
            "document.pdf",
            b"unsupported document",
            "application/pdf",
        )

    response = await client.post(
        url,
        headers=headers["reporter"],
        files={"file": file},
    )

    assert response.status_code == expected_status


async def test_oversized_attachment(attachment_context):
    client, url, _, headers = attachment_context

    oversized = b"x" * (10 * 1024 * 1024 + 1)

    response = await client.post(
        url,
        headers=headers["reporter"],
        files={
            "file": (
                "oversized.png",
                oversized,
                "image/png",
            )
        },
    )

    assert response.status_code == 413


async def test_private_incident_attachments(rbac_context):
    client, _, _, headers = rbac_context

    incident_id = await create_incident(
        client,
        headers["admin"],
    )

    url = f"{BASE_URL}/{incident_id}/attachments"

    response = await client.post(
        url,
        headers=headers["reporter"],
        files={
            "file": (
                "screenshot.png",
                create_png(),
                "image/png",
            )
        },
    )

    assert response.status_code == 404

    response = await client.get(
        url,
        headers=headers["reporter"],
    )

    assert response.status_code == 404


async def test_cross_incident_download_rejected(
    attachment_context,
):
    client, url, _, headers = attachment_context

    response = await client.post(
        url,
        headers=headers["reporter"],
        files={
            "file": (
                "screenshot.png",
                create_png(),
                "image/png",
            )
        },
    )

    assert response.status_code == 201

    attachment_id = response.json()["id"]

    another_incident_id = await create_incident(
        client,
        headers["reporter"],
    )

    response = await client.get(
        f"{BASE_URL}/{another_incident_id}/attachments/{attachment_id}/download",
        headers=headers["reporter"],
    )

    assert response.status_code == 404

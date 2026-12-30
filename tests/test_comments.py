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
async def comment_context(rbac_context):
    client, _, users, headers = rbac_context

    response = await client.post(
        BASE_URL,
        headers=headers["reporter"],
        json={
            "title": "Production service failure",
            "description": "Production service is unavailable.",
            "severity": "P1",
        },
    )

    assert response.status_code == 201

    incident_id = response.json()["id"]

    return (
        client,
        f"{BASE_URL}/{incident_id}/comments",
        users,
        headers,
    )


async def test_comment_crud(comment_context):
    client, url, users, headers = comment_context

    response = await client.post(
        url,
        headers=headers["reporter"],
        json={"content": "Initial incident report"},
    )

    assert response.status_code == 201

    comment = response.json()

    assert comment["user_id"] == users["reporter"]["id"]

    response = await client.get(
        url,
        headers=headers["engineer"],
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    comment_url = f"{url}/{comment['id']}"

    response = await client.patch(
        comment_url,
        headers=headers["reporter"],
        json={"content": "Updated incident report"},
    )

    assert response.status_code == 200
    assert response.json()["content"] == ("Updated incident report")

    response = await client.delete(
        comment_url,
        headers=headers["reporter"],
    )

    assert response.status_code == 204


async def test_comment_ownership(comment_context):
    client, url, _, headers = comment_context

    response = await client.post(
        url,
        headers=headers["reporter"],
        json={"content": "Reporter comment"},
    )

    assert response.status_code == 201

    comment_url = f"{url}/{response.json()['id']}"

    response = await client.patch(
        comment_url,
        headers=headers["engineer"],
        json={"content": "Unauthorized modification"},
    )

    assert response.status_code == 403

    response = await client.delete(
        comment_url,
        headers=headers["engineer"],
    )

    assert response.status_code == 403

    response = await client.delete(
        comment_url,
        headers=headers["admin"],
    )

    assert response.status_code == 204


async def test_private_incident_comments(rbac_context):
    client, _, _, headers = rbac_context

    response = await client.post(
        BASE_URL,
        headers=headers["admin"],
        json={
            "title": "Administrator incident",
            "description": "An internal operational issue.",
            "severity": "P2",
        },
    )

    assert response.status_code == 201

    url = f"{BASE_URL}/{response.json()['id']}/comments"

    response = await client.get(
        url,
        headers=headers["reporter"],
    )

    assert response.status_code == 404

    response = await client.post(
        url,
        headers=headers["reporter"],
        json={"content": "Unauthorized comment"},
    )

    assert response.status_code == 404


async def test_invalid_comment(comment_context):
    client, url, _, headers = comment_context

    response = await client.post(
        url,
        headers=headers["reporter"],
        json={"content": "   "},
    )

    assert response.status_code == 422

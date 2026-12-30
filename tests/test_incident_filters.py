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


async def create_incident(client, headers, title):
    response = await client.post(
        URL,
        headers=headers,
        json={
            "title": title,
            "description": "Example production incident.",
            "severity": "P1",
        },
    )

    assert response.status_code == 201
    return response.json()


async def test_search_and_ownership(rbac_context):
    client, _, users, headers = rbac_context

    database_incident = await create_incident(
        client,
        headers["reporter"],
        "PostgreSQL database failure",
    )

    await create_incident(
        client,
        headers["reporter"],
        "Kafka consumer lag",
    )

    await create_incident(
        client,
        headers["admin"],
        "Private database incident",
    )

    response = await client.get(
        URL,
        headers=headers["reporter"],
        params={"q": "DATABASE"},
    )

    assert response.status_code == 200

    assert [item["id"] for item in response.json()] == [database_incident["id"]]

    response = await client.get(
        URL,
        headers=headers["reporter"],
        params={"reporter_id": users["admin"]["id"]},
    )

    assert response.status_code == 200
    assert response.json() == []


async def test_assignment_filter(rbac_context):
    client, _, users, headers = rbac_context

    incident = await create_incident(
        client,
        headers["reporter"],
        "Critical service outage",
    )

    response = await client.patch(
        f"{URL}/{incident['id']}/assignment",
        headers=headers["admin"],
        json={"assignee_id": users["engineer"]["id"]},
    )

    assert response.status_code == 200

    response = await client.get(
        URL,
        headers=headers["reporter"],
        params={"assignee_id": users["engineer"]["id"]},
    )

    assert response.status_code == 200

    assert [item["id"] for item in response.json()] == [incident["id"]]


async def test_keyset_pagination(rbac_context):
    client, _, _, headers = rbac_context

    for index in range(3):
        await create_incident(
            client,
            headers["reporter"],
            f"Production incident number {index}",
        )

    params = {"limit": 1}
    seen = set()

    for _ in range(3):
        response = await client.get(
            URL,
            headers=headers["reporter"],
            params=params,
        )

        assert response.status_code == 200
        assert len(response.json()) == 1

        incident_id = response.json()[0]["id"]

        assert incident_id not in seen
        seen.add(incident_id)

        if response.headers["X-Has-More"] == "false":
            break

        params = {
            "limit": 1,
            "before_created_at": response.headers["X-Next-Before-Created-At"],
            "before_id": response.headers["X-Next-Before-Id"],
        }

    assert len(seen) == 3


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 101},
        {"offset": -1},
        {"before_id": "invalid"},
        {"q": "a"},
        {
            "created_from": "2026-12-02T00:00:00Z",
            "created_to": "2026-12-01T00:00:00Z",
        },
    ],
)
async def test_invalid_filters(rbac_context, params):
    client, _, _, headers = rbac_context

    response = await client.get(
        URL,
        headers=headers["reporter"],
        params=params,
    )

    assert response.status_code == 422

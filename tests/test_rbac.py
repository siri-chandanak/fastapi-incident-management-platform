import asyncio
import os

import pytest
import pytest_asyncio
from sqlalchemy import (
    func,
    select,
    update,
)

from incident_platform.core.enums import UserRole
from incident_platform.models import User

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="PostgreSQL integration tests are disabled",
    ),
]


USERS_URL = "/api/v1/users"
INCIDENTS_URL = "/api/v1/incidents"
REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"


INCIDENT_PAYLOAD = {
    "title": "Production API outage",
    "description": "Production API is returning HTTP 503.",
    "severity": "P1",
}


@pytest_asyncio.fixture
async def rbac_context(
    registration_context,
    cleanup_test_accounts,
):

    client, session_factory, base_email = registration_context

    emails = {
        "admin": f"admin-{base_email}",
        "engineer": f"engineer-{base_email}",
        "reporter": f"reporter-{base_email}",
    }

    users = {}
    headers = {}

    try:
        # Register three independent test accounts.
        for name, email in emails.items():
            response = await client.post(
                REGISTER_URL,
                json={
                    "name": f"Test {name}",
                    "email": email,
                    "password": "example-only-long-password",
                },
            )

            assert response.status_code == 201

            users[name] = response.json()

        # Trusted test database setup only.
        async with session_factory.begin() as session:
            await session.execute(
                update(User)
                .where(User.email == emails["admin"])
                .values(role=UserRole.ADMINISTRATOR)
            )

            await session.execute(
                update(User).where(User.email == emails["engineer"]).values(role=UserRole.ENGINEER)
            )

        # Authenticate all three accounts.
        for name, email in emails.items():
            response = await client.post(
                LOGIN_URL,
                json={
                    "email": email,
                    "password": "example-only-long-password",
                },
            )

            assert response.status_code == 200

            token = response.json()["access_token"]

            headers[name] = {
                "Authorization": f"Bearer {token}",
            }

        yield (
            client,
            session_factory,
            users,
            headers,
        )

    finally:
        await cleanup_test_accounts(
            session_factory,
            list(emails.values()),
        )


async def test_unauthenticated_requests_rejected(
    rbac_context,
):

    client, _, _, _ = rbac_context

    users_response = await client.get(USERS_URL)

    incidents_response = await client.get(INCIDENTS_URL)

    create_response = await client.post(
        INCIDENTS_URL,
        json=INCIDENT_PAYLOAD,
    )

    assert users_response.status_code == 401

    assert incidents_response.status_code == 401

    assert create_response.status_code == 401


async def test_admin_only_user_management(
    rbac_context,
):

    client, _, users, headers = rbac_context

    admin_response = await client.get(
        USERS_URL,
        headers=headers["admin"],
        params={
            "role": "REPORTER",
            "limit": 100,
        },
    )

    assert admin_response.status_code == 200

    returned_users = admin_response.json()

    assert all(user["role"] == "REPORTER" for user in returned_users)

    assert any(user["id"] == users["reporter"]["id"] for user in returned_users)

    reporter_response = await client.get(
        USERS_URL,
        headers=headers["reporter"],
    )

    engineer_response = await client.get(
        USERS_URL,
        headers=headers["engineer"],
    )

    assert reporter_response.status_code == 403

    assert engineer_response.status_code == 403


async def test_administrator_can_change_role(
    rbac_context,
):

    client, _, users, headers = rbac_context

    reporter_id = users["reporter"]["id"]

    response = await client.patch(
        f"{USERS_URL}/{reporter_id}/role",
        headers=headers["admin"],
        json={"role": "ENGINEER"},
    )

    assert response.status_code == 200

    assert response.json()["role"] == "ENGINEER"

    # The existing JWT should reflect current database roles.
    current_user = await client.get(
        f"{USERS_URL}/me",
        headers=headers["reporter"],
    )

    assert current_user.status_code == 200

    assert current_user.json()["role"] == "ENGINEER"


async def test_non_admin_role_changes_rejected(
    rbac_context,
):

    client, _, users, headers = rbac_context

    reporter_id = users["reporter"]["id"]

    for role in ("reporter", "engineer"):
        response = await client.patch(
            f"{USERS_URL}/{reporter_id}/role",
            headers=headers[role],
            json={"role": "ADMINISTRATOR"},
        )

        assert response.status_code == 403

    user_response = await client.get(
        f"{USERS_URL}/{reporter_id}",
        headers=headers["admin"],
    )

    assert user_response.status_code == 200

    assert user_response.json()["role"] == "REPORTER"


async def test_administrator_self_modification_rejected(
    rbac_context,
):

    client, _, users, headers = rbac_context

    admin_id = users["admin"]["id"]

    role_response = await client.patch(
        f"{USERS_URL}/{admin_id}/role",
        headers=headers["admin"],
        json={"role": "REPORTER"},
    )

    active_response = await client.patch(
        f"{USERS_URL}/{admin_id}/active",
        headers=headers["admin"],
        json={"is_active": False},
    )

    assert role_response.status_code == 403

    assert active_response.status_code == 403


async def test_admin_can_deactivate_and_reactivate_user(
    rbac_context,
):

    client, _, users, headers = rbac_context

    reporter_id = users["reporter"]["id"]

    deactivate = await client.patch(
        f"{USERS_URL}/{reporter_id}/active",
        headers=headers["admin"],
        json={"is_active": False},
    )

    assert deactivate.status_code == 200

    assert deactivate.json()["is_active"] is False

    protected_response = await client.get(
        f"{USERS_URL}/me",
        headers=headers["reporter"],
    )

    assert protected_response.status_code == 401

    reactivate = await client.patch(
        f"{USERS_URL}/{reporter_id}/active",
        headers=headers["admin"],
        json={"is_active": True},
    )

    assert reactivate.status_code == 200

    assert reactivate.json()["is_active"] is True


async def test_incident_ownership_isolation(
    rbac_context,
):

    client, _, users, headers = rbac_context

    reporter_incident = await client.post(
        INCIDENTS_URL,
        headers=headers["reporter"],
        json=INCIDENT_PAYLOAD,
    )

    assert reporter_incident.status_code == 201

    assert reporter_incident.json()["reporter_id"] == (users["reporter"]["id"])

    admin_incident = await client.post(
        INCIDENTS_URL,
        headers=headers["admin"],
        json=INCIDENT_PAYLOAD,
    )

    assert admin_incident.status_code == 201

    private_id = admin_incident.json()["id"]

    list_response = await client.get(
        INCIDENTS_URL,
        headers=headers["reporter"],
        params={"limit": 1},
    )

    assert list_response.status_code == 200

    assert len(list_response.json()) == 1

    assert list_response.json()[0]["id"] == (reporter_incident.json()["id"])

    unauthorized_get = await client.get(
        f"{INCIDENTS_URL}/{private_id}",
        headers=headers["reporter"],
    )

    assert unauthorized_get.status_code == 404

    unauthorized_patch = await client.patch(
        f"{INCIDENTS_URL}/{private_id}",
        headers=headers["reporter"],
        json={"severity": "P2"},
    )

    assert unauthorized_patch.status_code == 404

    engineer_list = await client.get(
        INCIDENTS_URL,
        headers=headers["engineer"],
    )

    assert engineer_list.status_code == 200

    returned_ids = {incident["id"] for incident in engineer_list.json()}

    assert {
        reporter_incident.json()["id"],
        admin_incident.json()["id"],
    }.issubset(returned_ids)


async def test_incident_modification_permissions(
    rbac_context,
):

    client, _, users, headers = rbac_context

    injection = await client.post(
        INCIDENTS_URL,
        headers=headers["reporter"],
        json={
            **INCIDENT_PAYLOAD,
            "reporter_id": users["admin"]["id"],
        },
    )

    assert injection.status_code == 422

    created = await client.post(
        INCIDENTS_URL,
        headers=headers["reporter"],
        json=INCIDENT_PAYLOAD,
    )

    assert created.status_code == 201

    incident_id = created.json()["id"]

    incident_url = f"{INCIDENTS_URL}/{incident_id}"

    owner_update = await client.patch(
        incident_url,
        headers=headers["reporter"],
        json={"severity": "P2"},
    )

    assert owner_update.status_code == 200

    engineer_update = await client.patch(
        incident_url,
        headers=headers["engineer"],
        json={"severity": "P3"},
    )

    assert engineer_update.status_code == 403

    reporter_delete = await client.delete(
        incident_url,
        headers=headers["reporter"],
    )

    assert reporter_delete.status_code == 403

    admin_delete = await client.delete(
        incident_url,
        headers=headers["admin"],
    )

    assert admin_delete.status_code == 204

    result = await client.get(
        incident_url,
        headers=headers["reporter"],
    )

    assert result.status_code == 404


async def test_concurrent_administrator_demotion(
    rbac_context,
):

    client, session_factory, users, headers = rbac_context

    admin_id = users["admin"]["id"]
    engineer_id = users["engineer"]["id"]

    promote = await client.patch(
        f"{USERS_URL}/{engineer_id}/role",
        headers=headers["admin"],
        json={"role": "ADMINISTRATOR"},
    )

    assert promote.status_code == 200

    first, second = await asyncio.gather(
        client.patch(
            f"{USERS_URL}/{engineer_id}/role",
            headers=headers["admin"],
            json={"role": "REPORTER"},
        ),
        client.patch(
            f"{USERS_URL}/{admin_id}/role",
            headers=headers["engineer"],
            json={"role": "REPORTER"},
        ),
    )

    assert sorted(
        [
            first.status_code,
            second.status_code,
        ]
    ) == [200, 403]

    async with session_factory() as session:
        administrator_count = await session.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.email.in_(
                    [
                        users["admin"]["email"],
                        users["engineer"]["email"],
                    ]
                ),
                User.role == UserRole.ADMINISTRATOR,
                User.is_active.is_(True),
            )
        )

        assert administrator_count == 1

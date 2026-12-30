import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from incident_platform.models import PasswordResetToken
from incident_platform.services.email import EmailService
from incident_platform.services.password_reset import (
    hash_reset_token,
)

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="Database integration tests are disabled",
    ),
]

RegistrationContext = tuple[
    AsyncClient,
    async_sessionmaker[AsyncSession],
    str,
]

OLD_PASSWORD = "Original-Password-2026!"
NEW_PASSWORD = "Updated-Password-2026!"

AUTH_URL = "/api/v1/auth"
RESET_URL = f"{AUTH_URL}/password-reset"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def reset_emails(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[str, str]]:
    messages: list[tuple[str, str]] = []

    def capture_reset(
        _self: EmailService,
        recipient: str,
        token: str,
    ) -> None:
        messages.append((recipient, token))

    def capture_changed(
        _self: EmailService,
        _recipient: str,
    ) -> None:
        pass

    monkeypatch.setattr(
        EmailService,
        "send_password_reset",
        capture_reset,
    )

    monkeypatch.setattr(
        EmailService,
        "send_password_changed",
        capture_changed,
    )

    return messages


async def register_account(
    client: AsyncClient,
    email: str,
) -> None:
    response = await client.post(
        f"{AUTH_URL}/register",
        json={
            "name": "Password Reset Test",
            "email": email,
            "password": OLD_PASSWORD,
        },
    )

    assert response.status_code == 201


async def test_password_reset_full_flow(
    registration_context: RegistrationContext,
    reset_emails: list[tuple[str, str]],
) -> None:
    client, _, email = registration_context

    await register_account(client, email)

    login_response = await client.post(
        f"{AUTH_URL}/login",
        json={
            "email": email,
            "password": OLD_PASSWORD,
        },
    )

    assert login_response.status_code == 200

    old_token = login_response.json()["access_token"]

    reset_response = await client.post(
        RESET_URL,
        json={"email": email},
    )

    assert reset_response.status_code == 202
    assert len(reset_emails) == 1
    assert reset_emails[0][0] == email

    unknown_response = await client.post(
        RESET_URL,
        json={"email": f"{uuid4().hex}@example.com"},
    )

    assert unknown_response.status_code == 202
    assert unknown_response.json() == reset_response.json()
    assert len(reset_emails) == 1

    # Request another token before resetting.
    response = await client.post(
        RESET_URL,
        json={"email": email},
    )

    assert response.status_code == 202
    assert len(reset_emails) == 2

    payload = {
        "token": reset_emails[0][1],
        "new_password": NEW_PASSWORD,
        "confirm_password": NEW_PASSWORD,
    }

    confirm_response = await client.post(
        f"{RESET_URL}/confirm",
        json=payload,
    )

    assert confirm_response.status_code == 200

    # The consumed token must not work again.
    replay_response = await client.post(
        f"{RESET_URL}/confirm",
        json=payload,
    )

    assert replay_response.status_code == 400

    # Other outstanding tokens must be invalidated.
    payload["token"] = reset_emails[1][1]

    other_token_response = await client.post(
        f"{RESET_URL}/confirm",
        json=payload,
    )

    assert other_token_response.status_code == 400

    # Old access token must be rejected.
    me_response = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {old_token}"},
    )

    assert me_response.status_code == 401

    # Old password must be rejected.
    old_login = await client.post(
        f"{AUTH_URL}/login",
        json={
            "email": email,
            "password": OLD_PASSWORD,
        },
    )

    assert old_login.status_code == 401

    # New password must work.
    new_login = await client.post(
        f"{AUTH_URL}/login",
        json={
            "email": email,
            "password": NEW_PASSWORD,
        },
    )

    assert new_login.status_code == 200

    new_token = new_login.json()["access_token"]

    me_response = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {new_token}"},
    )

    assert me_response.status_code == 200


async def test_expired_reset_token(
    registration_context: RegistrationContext,
    reset_emails: list[tuple[str, str]],
) -> None:
    client, session_factory, email = registration_context

    await register_account(client, email)

    response = await client.post(
        RESET_URL,
        json={"email": email},
    )

    assert response.status_code == 202

    raw_token = reset_emails[0][1]
    now = datetime.now(UTC)

    async with session_factory() as session, session.begin():
        await session.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.token_hash == hash_reset_token(raw_token))
            .values(
                created_at=now - timedelta(minutes=20),
                expires_at=now - timedelta(minutes=5),
            )
        )

    response = await client.post(
        f"{RESET_URL}/confirm",
        json={
            "token": raw_token,
            "new_password": NEW_PASSWORD,
            "confirm_password": NEW_PASSWORD,
        },
    )

    assert response.status_code == 400


async def test_password_confirmation_mismatch(
    registration_context: RegistrationContext,
) -> None:
    client, _, _ = registration_context

    response = await client.post(
        f"{RESET_URL}/confirm",
        json={
            "token": "a" * 43,
            "new_password": NEW_PASSWORD,
            "confirm_password": OLD_PASSWORD,
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "same_token",
    [True, False],
)
async def test_concurrent_password_reset(
    registration_context: RegistrationContext,
    reset_emails: list[tuple[str, str]],
    same_token: bool,
) -> None:
    client, _, email = registration_context

    await register_account(client, email)

    response = await client.post(
        RESET_URL,
        json={"email": email},
    )

    assert response.status_code == 202

    first_token = reset_emails[0][1]
    second_token = first_token

    if not same_token:
        response = await client.post(
            RESET_URL,
            json={"email": email},
        )

        assert response.status_code == 202
        second_token = reset_emails[1][1]

    first, second = await asyncio.gather(
        client.post(
            f"{RESET_URL}/confirm",
            json={
                "token": first_token,
                "new_password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
        ),
        client.post(
            f"{RESET_URL}/confirm",
            json={
                "token": second_token,
                "new_password": NEW_PASSWORD,
                "confirm_password": NEW_PASSWORD,
            },
        ),
    )

    assert sorted([first.status_code, second.status_code]) == [200, 400]

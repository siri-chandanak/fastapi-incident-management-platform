import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from sqlalchemy import update

from incident_platform.config import get_jwt_settings
from incident_platform.core.jwt import JWTManager
from incident_platform.models import User

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="PostgreSQL integration tests are disabled",
    ),
]


REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"
ME_URL = "/api/v1/users/me"


async def register_and_login(client, email):

    credentials = {
        "email": email,
        "password": "example-only-long-password",
    }

    registration = await client.post(
        REGISTER_URL,
        json={
            "name": "Authentication Test User",
            **credentials,
        },
    )

    assert registration.status_code == 201

    login = await client.post(
        LOGIN_URL,
        json=credentials,
    )

    assert login.status_code == 200

    return registration, login, credentials


async def test_login_and_get_current_user(
    registration_context,
):

    client, _, email = registration_context

    registration, login, _ = await register_and_login(
        client,
        email,
    )

    token_response = login.json()

    assert token_response["token_type"] == "bearer"

    assert token_response["expires_in"] == (get_jwt_settings().jwt_access_token_minutes * 60)

    assert login.headers["cache-control"] == "no-store"

    token = token_response["access_token"]

    response = await client.get(
        ME_URL,
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 200

    user = response.json()

    assert user["id"] == registration.json()["id"]
    assert user["email"] == email
    assert user["role"] == "REPORTER"

    assert "password" not in user
    assert "password_hash" not in user


async def test_invalid_credentials_have_same_response(
    registration_context,
):

    client, session_factory, email = registration_context

    _, _, credentials = await register_and_login(
        client,
        email,
    )

    wrong_password = await client.post(
        LOGIN_URL,
        json={
            **credentials,
            "password": "incorrect-example-password",
        },
    )

    unknown_email = await client.post(
        LOGIN_URL,
        json={
            **credentials,
            "email": f"missing-{uuid4().hex}@example.com",
        },
    )

    async with session_factory.begin() as session:
        await session.execute(update(User).where(User.email == email).values(is_active=False))

    inactive_account = await client.post(
        LOGIN_URL,
        json=credentials,
    )

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert inactive_account.status_code == 401

    assert wrong_password.json() == unknown_email.json() == inactive_account.json()


async def test_missing_access_token(
    registration_context,
):

    client, _, _ = registration_context

    response = await client.get(ME_URL)

    assert response.status_code == 401

    assert response.headers["www-authenticate"] == "Bearer"

    assert response.json()["error"]["code"] == ("UNAUTHORIZED")


async def test_tampered_access_token(
    registration_context,
):

    client, _, email = registration_context

    _, login, _ = await register_and_login(
        client,
        email,
    )

    token = login.json()["access_token"]

    header, payload, signature = token.split(".")

    replacement = "A" if signature[0] != "A" else "B"

    tampered_token = f"{header}.{payload}.{replacement}{signature[1:]}"

    response = await client.get(
        ME_URL,
        headers={
            "Authorization": f"Bearer {tampered_token}",
        },
    )

    assert response.status_code == 401


async def test_expired_access_token(
    registration_context,
):

    client, _, email = registration_context

    registration, _, _ = await register_and_login(
        client,
        email,
    )

    settings = get_jwt_settings()

    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": registration.json()["id"],
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": now - timedelta(minutes=30),
            "nbf": now - timedelta(minutes=30),
            "exp": now - timedelta(minutes=1),
            "jti": str(uuid4()),
            "token_type": "access",
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )

    response = await client.get(
        ME_URL,
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 401


async def test_deactivated_user_with_valid_token(
    registration_context,
):

    client, session_factory, email = registration_context

    _, login, _ = await register_and_login(
        client,
        email,
    )

    token = login.json()["access_token"]

    async with session_factory.begin() as session:
        await session.execute(update(User).where(User.email == email).values(is_active=False))

    response = await client.get(
        ME_URL,
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 401


async def test_token_for_nonexistent_user(
    registration_context,
):

    client, _, _ = registration_context

    manager = JWTManager(get_jwt_settings())

    token = manager.create_access_token(uuid4())

    response = await client.get(
        ME_URL,
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 401

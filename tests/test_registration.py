import asyncio
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from incident_platform.config import get_settings
from incident_platform.core.security import PasswordManager
from incident_platform.db.session import (
    create_session_factory,
    get_db_session,
)
from incident_platform.main import create_app
from incident_platform.models import User

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="PostgreSQL integration tests are disabled",
    ),
]


REGISTER_URL = "/api/v1/auth/register"


def registration_payload(email: str) -> dict:

    return {
        "name": "Test User",
        "email": email,
        "password": "example-only-long-password",
    }


@pytest_asyncio.fixture
async def registration_context():

    settings = get_settings()

    test_url = settings.database_url.set(database="incident_test_db")

    engine = create_async_engine(
        test_url,
        poolclass=NullPool,
    )

    session_factory = create_session_factory(engine)

    email = f"step6-{uuid4().hex}@example.com"

    app = create_app()

    async def override_db_session():

        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db_session

    try:
        async with engine.connect() as connection:
            database_name = await connection.scalar(text("SELECT current_database()"))

            assert database_name == "incident_test_db"

        try:
            async with app.router.lifespan_context(app):
                transport = ASGITransport(app=app)

                async with AsyncClient(
                    transport=transport,
                    base_url="http://test",
                ) as client:
                    yield client, session_factory, email

        finally:
            async with session_factory.begin() as session:
                await session.execute(delete(User).where(User.email == email))

    finally:
        app.dependency_overrides.clear()

        await engine.dispose()


async def test_successful_registration(
    registration_context,
):

    client, session_factory, email = registration_context

    payload = registration_payload(email)

    response = await client.post(
        REGISTER_URL,
        json=payload,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == email
    assert data["role"] == "REPORTER"
    assert data["is_active"] is True
    assert "id" in data

    assert "password" not in data
    assert "password_hash" not in data

    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))

        assert user is not None

        assert user.password_hash.startswith("$argon2id$")

        assert user.password_hash != payload["password"]

        password_manager = PasswordManager()

        assert await password_manager.verify_password(
            payload["password"],
            user.password_hash,
        )


async def test_duplicate_registration(
    registration_context,
):

    client, _, email = registration_context

    first = await client.post(
        REGISTER_URL,
        json=registration_payload(email),
    )

    assert first.status_code == 201

    second = await client.post(
        REGISTER_URL,
        json=registration_payload(email.upper()),
    )

    assert second.status_code == 409

    assert second.json()["error"]["code"] == ("RESOURCE_CONFLICT")


async def test_concurrent_duplicate_registration(
    registration_context,
):

    client, session_factory, email = registration_context

    payload = registration_payload(email)

    first, second = await asyncio.gather(
        client.post(
            REGISTER_URL,
            json=payload,
        ),
        client.post(
            REGISTER_URL,
            json=payload,
        ),
    )

    assert sorted(
        [
            first.status_code,
            second.status_code,
        ]
    ) == [201, 409]

    async with session_factory() as session:
        user_count = await session.scalar(
            select(func.count()).select_from(User).where(User.email == email)
        )

        assert user_count == 1


async def test_registration_rejects_role_injection(
    registration_context,
):

    client, session_factory, email = registration_context

    payload = {
        **registration_payload(email),
        "role": "ADMINISTRATOR",
    }

    response = await client.post(
        REGISTER_URL,
        json=payload,
    )

    assert response.status_code == 422

    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))

        assert user is None

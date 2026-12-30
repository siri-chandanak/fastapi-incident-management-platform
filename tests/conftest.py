import os
from collections.abc import AsyncIterator, Iterator
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from incident_platform.config import (
    get_attachment_settings,
    get_redis_settings,
    get_settings,
)
from incident_platform.core.enums import (
    UserRole,
)
from incident_platform.db.session import get_db_session
from incident_platform.main import create_app
from incident_platform.models import (
    Attachment,
    Comment,
    Incident,
    PasswordResetToken,
    StatusHistory,
    User,
)
from incident_platform.services.email import EmailService
from incident_platform.services.notifications import (
    IncidentNotification,
)

TEST_DATABASE_NAME = "incident_test_db"
REGISTER_URL = "/api/v1/auth/register"
LOGIN_URL = "/api/v1/auth/login"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def registration_context(
    cleanup_test_accounts,
) -> AsyncIterator[
    tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        str,
    ]
]:
    if os.getenv("INCIDENT_RUN_DB_TESTS") != "1":
        pytest.skip("Database integration tests are disabled")

    settings = get_settings()

    database_url = settings.database_url.set(database=TEST_DATABASE_NAME)

    engine = create_async_engine(
        database_url,
        poolclass=NullPool,
    )

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    email = f"api-test-{uuid4().hex}@example.com"

    try:
        # Safety check: never run cleanup against
        # the development or production database.
        async with engine.connect() as connection:
            result = await connection.execute(text("SELECT current_database()"))

            current_database = result.scalar_one()

            if current_database != TEST_DATABASE_NAME:
                pytest.fail("Integration tests must use the test database")

        app = create_app()

        async def override_db_session() -> AsyncIterator[AsyncSession]:
            async with session_factory() as session:
                yield session

        app.dependency_overrides[get_db_session] = override_db_session

        try:
            async with (
                app.router.lifespan_context(app),
                AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://test",
                ) as client,
            ):
                yield client, session_factory, email

        finally:
            app.dependency_overrides.clear()

            # Step 11:
            # Clean up incidents, dependent records,
            # password reset tokens, and the test user.
            await cleanup_test_accounts(
                session_factory,
                [email],
            )

    finally:
        await engine.dispose()


@pytest.fixture(autouse=True)
def isolate_rate_limit_namespace(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    monkeypatch.setenv(
        "INCIDENT_RATE_LIMIT_NAMESPACE",
        f"incident-platform:test:{uuid4().hex}",
    )

    get_redis_settings.cache_clear()

    try:
        yield

    finally:
        get_redis_settings.cache_clear()


@pytest.fixture
def cleanup_test_accounts():

    async def cleanup(
        session_factory,
        emails: list[str],
    ) -> None:

        async with session_factory.begin() as session:
            database_name = await session.scalar(text("SELECT current_database()"))

            assert database_name == "incident_test_db"

            user_ids = select(User.id).where(User.email.in_(emails))

            incident_ids = select(Incident.id).where(Incident.reporter_id.in_(user_ids))

            await session.execute(
                delete(StatusHistory).where(StatusHistory.incident_id.in_(incident_ids))
            )

            await session.execute(delete(Comment).where(Comment.incident_id.in_(incident_ids)))

            await session.execute(
                delete(Attachment).where(Attachment.incident_id.in_(incident_ids))
            )

            await session.execute(delete(Incident).where(Incident.reporter_id.in_(user_ids)))

            await session.execute(
                delete(PasswordResetToken).where(PasswordResetToken.user_id.in_(user_ids))
            )

            await session.execute(delete(User).where(User.email.in_(emails)))

    return cleanup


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

            assert response.status_code == 201, response.text

            users[name] = response.json()

        # Assign roles directly through the test database.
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

            assert response.status_code == 200, response.text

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


@pytest.fixture(autouse=True)
def isolate_attachment_directory(
    monkeypatch,
    tmp_path,
):

    monkeypatch.setenv(
        "INCIDENT_ATTACHMENT_DIRECTORY",
        str(tmp_path / "attachments"),
    )

    get_attachment_settings.cache_clear()

    try:
        yield

    finally:
        get_attachment_settings.cache_clear()


@pytest.fixture(autouse=True)
def incident_notifications(monkeypatch):

    messages: list[IncidentNotification] = []

    def capture(
        self,
        notification: IncidentNotification,
    ) -> None:
        messages.append(notification)

    monkeypatch.setattr(
        EmailService,
        "send_incident_notification",
        capture,
    )

    return messages

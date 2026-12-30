import os
from collections.abc import AsyncIterator, Iterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from incident_platform.config import get_redis_settings, get_settings
from incident_platform.db.session import get_db_session
from incident_platform.main import create_app
from incident_platform.models import PasswordResetToken, User

TEST_DATABASE_NAME = "incident_test_db"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def registration_context() -> AsyncIterator[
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

            async with session_factory() as session, session.begin():
                # Step 9.14:
                # Delete dependent password reset tokens first.
                await session.execute(
                    delete(PasswordResetToken).where(
                        PasswordResetToken.user_id.in_(select(User.id).where(User.email == email))
                    )
                )

                # Delete only the temporary test user.
                await session.execute(delete(User).where(User.email == email))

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

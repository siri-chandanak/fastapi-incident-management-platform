from uuid import uuid4

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from incident_platform.config import get_settings
from incident_platform.db.session import (
    create_session_factory,
    get_db_session,
)
from incident_platform.main import create_app
from incident_platform.models import User


@pytest_asyncio.fixture
async def registration_context():

    settings = get_settings()

    test_url = settings.database_url.set(database="incident_test_db")

    engine = create_async_engine(
        test_url,
        poolclass=NullPool,
    )

    session_factory = create_session_factory(engine)

    email = f"api-test-{uuid4().hex}@example.com"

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

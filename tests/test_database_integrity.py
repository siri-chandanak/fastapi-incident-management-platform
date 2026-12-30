import os
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from incident_platform.config import get_settings

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("INCIDENT_RUN_DB_TESTS") != "1",
        reason="PostgreSQL integration tests are disabled",
    ),
]


@pytest_asyncio.fixture
async def connection() -> AsyncIterator[AsyncConnection]:

    settings = get_settings()

    test_url = settings.database_url.set(database="incident_test_db")

    engine = create_async_engine(
        test_url,
        poolclass=NullPool,
    )

    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()

            try:
                database_name = await conn.scalar(text("SELECT current_database()"))

                assert database_name == "incident_test_db"

                yield conn

            finally:
                await transaction.rollback()

    finally:
        await engine.dispose()


async def insert_user(
    connection: AsyncConnection,
    email: str | None = None,
) -> UUID:

    user_id = uuid4()

    await connection.execute(
        text(
            """
            INSERT INTO users (
                id,
                name,
                email,
                password_hash
            )
            VALUES (
                :id,
                :name,
                :email,
                :password_hash
            )
            """
        ),
        {
            "id": user_id,
            "name": "Test User",
            "email": email or f"{uuid4().hex}@example.com",
            "password_hash": "test-only-placeholder",
        },
    )

    return user_id


async def insert_incident(
    connection: AsyncConnection,
    reporter_id: UUID,
    severity: str = "P1",
) -> UUID:

    incident_id = uuid4()

    await connection.execute(
        text(
            """
            INSERT INTO incidents (
                id,
                title,
                description,
                severity,
                reporter_id
            )
            VALUES (
                :id,
                :title,
                :description,
                :severity,
                :reporter_id
            )
            """
        ),
        {
            "id": incident_id,
            "title": "Production API outage",
            "description": "Production API is returning errors.",
            "severity": severity,
            "reporter_id": reporter_id,
        },
    )

    return incident_id


async def test_migrated_tables(connection):

    tables = await connection.run_sync(lambda conn: set(inspect(conn).get_table_names()))

    assert {
        "users",
        "incidents",
        "comments",
        "attachments",
        "status_history",
        "password_reset_tokens",
        "alembic_version",
    }.issubset(tables)


async def test_server_defaults(connection):

    user_id = await insert_user(connection)

    result = await connection.execute(
        text(
            """
            SELECT role, is_active
            FROM users
            WHERE id = :id
            """
        ),
        {"id": user_id},
    )

    user = result.one()

    assert user.role == "REPORTER"
    assert user.is_active is True

    incident_id = await insert_incident(
        connection,
        user_id,
    )

    incident_status = await connection.scalar(
        text(
            """
            SELECT status
            FROM incidents
            WHERE id = :id
            """
        ),
        {"id": incident_id},
    )

    assert incident_status == "OPEN"


async def test_duplicate_email_rejected(connection):

    email = f"{uuid4().hex}@example.com"

    await insert_user(connection, email)

    with pytest.raises(
        IntegrityError,
        match="uq_users_email",
    ):
        await insert_user(connection, email)


async def test_invalid_role_rejected(connection):

    user_id = await insert_user(connection)

    with pytest.raises(
        IntegrityError,
        match="ck_users_role",
    ):
        await connection.execute(
            text(
                """
                UPDATE users
                SET role = 'OWNER'
                WHERE id = :id
                """
            ),
            {"id": user_id},
        )


async def test_invalid_severity_rejected(connection):

    user_id = await insert_user(connection)

    with pytest.raises(
        IntegrityError,
        match="ck_incidents_severity",
    ):
        await insert_incident(
            connection,
            user_id,
            severity="PX",
        )


async def test_foreign_key_rejects_missing_reporter(
    connection,
):

    nonexistent_user_id = uuid4()

    with pytest.raises(
        IntegrityError,
        match="fk_incidents_reporter_id_users",
    ):
        await insert_incident(
            connection,
            nonexistent_user_id,
        )


async def test_attachment_size_rejected(connection):

    user_id = await insert_user(connection)

    incident_id = await insert_incident(
        connection,
        user_id,
    )

    with pytest.raises(
        IntegrityError,
        match="ck_attachments_valid_size",
    ):
        await connection.execute(
            text(
                """
                INSERT INTO attachments (
                    id,
                    incident_id,
                    uploaded_by,
                    original_filename,
                    object_key,
                    content_type,
                    size_bytes
                )
                VALUES (
                    :id,
                    :incident_id,
                    :uploaded_by,
                    'screenshot.png',
                    :object_key,
                    'image/png',
                    20971520
                )
                """
            ),
            {
                "id": uuid4(),
                "incident_id": incident_id,
                "uploaded_by": user_id,
                "object_key": f"test/{uuid4()}.png",
            },
        )


async def test_noop_status_transition_rejected(
    connection,
):

    user_id = await insert_user(connection)

    incident_id = await insert_incident(
        connection,
        user_id,
    )

    with pytest.raises(
        IntegrityError,
        match="ck_status_history_valid_change",
    ):
        await connection.execute(
            text(
                """
                INSERT INTO status_history (
                    id,
                    incident_id,
                    changed_by,
                    old_status,
                    new_status
                )
                VALUES (
                    :id,
                    :incident_id,
                    :changed_by,
                    'OPEN',
                    'OPEN'
                )
                """
            ),
            {
                "id": uuid4(),
                "incident_id": incident_id,
                "changed_by": user_id,
            },
        )


async def test_invalid_token_expiration_rejected(
    connection,
):

    user_id = await insert_user(connection)

    with pytest.raises(
        IntegrityError,
        match="ck_password_reset_tokens_valid_expiration",
    ):
        await connection.execute(
            text(
                """
                INSERT INTO password_reset_tokens (
                    id,
                    user_id,
                    token_hash,
                    expires_at
                )
                VALUES (
                    :id,
                    :user_id,
                    :token_hash,
                    CURRENT_TIMESTAMP - INTERVAL '1 hour'
                )
                """
            ),
            {
                "id": uuid4(),
                "user_id": user_id,
                "token_hash": "a" * 64,
            },
        )

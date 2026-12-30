import asyncio
from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from incident_platform.config import Settings


def create_db_engine(
    settings: Settings,
) -> AsyncEngine:

    return create_async_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        connect_args={"timeout": 5},
    )


def create_session_factory(
    engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:

    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def get_db_session(
    request: Request,
) -> AsyncIterator[AsyncSession]:

    session_factory = request.app.state.session_factory

    async with session_factory() as session:
        yield session


async def check_database(
    engine: AsyncEngine,
) -> None:

    async with asyncio.timeout(3):
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from incident_platform.api.v1.endpoints import health
from incident_platform.api.v1.router import api_router
from incident_platform.config import get_settings
from incident_platform.core.error_handlers import (
    register_exception_handlers,
)
from incident_platform.core.security import PasswordManager
from incident_platform.db.session import (
    create_db_engine,
    create_session_factory,
)


@asynccontextmanager
async def lifespan(
    app: FastAPI,
) -> AsyncIterator[None]:

    settings = get_settings()

    engine = create_db_engine(settings)

    try:
        app.state.db_engine = engine

        app.state.session_factory = create_session_factory(engine)

        app.state.password_manager = PasswordManager()

        yield

    finally:
        await engine.dispose()


def create_app() -> FastAPI:

    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        description=("Incident tracking and management platform for engineering and DevOps teams."),
        lifespan=lifespan,
    )

    # Temporary incident storage until Step 11.
    app.state.incidents = {}

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(api_router)

    return app


app = create_app()

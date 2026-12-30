from fastapi import FastAPI

from incident_platform.api.v1.endpoints import health
from incident_platform.api.v1.router import api_router
from incident_platform.config import get_settings
from incident_platform.core.error_handlers import (
    register_exception_handlers,
)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        description=("Incident tracking and management platform for engineering and DevOps teams."),
    )

    # Temporary in-memory incident storage.
    app.state.incidents = {}

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(api_router)

    return app


app = create_app()

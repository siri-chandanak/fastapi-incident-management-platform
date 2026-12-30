from fastapi import FastAPI, status

from incident_platform.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        description=(
            "Incident tracking and management platform "
            "for engineering and DevOps teams."
        ),
    )

    @app.get(
        "/health/live",
        tags=["Health"],
        status_code=status.HTTP_200_OK,
    )
    async def liveness() -> dict[str, str]:
        return {"status": "alive"}

    return app


app = create_app()
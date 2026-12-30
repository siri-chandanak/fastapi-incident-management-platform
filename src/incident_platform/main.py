from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from secrets import token_urlsafe

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from incident_platform.api.v1.endpoints import health
from incident_platform.api.v1.router import api_router
from incident_platform.config import (
    get_attachment_settings,
    get_jwt_settings,
    get_redis_settings,
    get_settings,
)
from incident_platform.core.error_handlers import (
    register_exception_handlers,
)
from incident_platform.core.jwt import JWTManager
from incident_platform.core.observability import (
    ObservabilityMiddleware,
    configure_logging,
    metrics_router,
)
from incident_platform.core.rate_limit import RateLimiter
from incident_platform.core.redis import create_redis_client
from incident_platform.core.security import PasswordManager
from incident_platform.db.session import (
    create_db_engine,
    create_session_factory,
)
from incident_platform.storage.factory import (
    create_attachment_storage,
)
from incident_platform.web.router import PACKAGE_DIR
from incident_platform.web.router import router as web_router


@asynccontextmanager
async def lifespan(
    app: FastAPI,
) -> AsyncIterator[None]:
    settings = get_settings()
    redis_settings = get_redis_settings()

    engine = create_db_engine(settings)

    try:
        redis_client = create_redis_client(redis_settings)

        try:
            app.state.db_engine = engine

            app.state.session_factory = create_session_factory(engine)

            app.state.jwt_manager = JWTManager(get_jwt_settings())

            password_manager = PasswordManager()

            app.state.password_manager = password_manager

            app.state.dummy_password_hash = await password_manager.hash_password(token_urlsafe(32))

            # Step 10: Redis and rate limiting.
            app.state.redis_client = redis_client

            app.state.rate_limiter = RateLimiter(
                redis_client=redis_client,
                settings=redis_settings,
            )

            attachment_storage = create_attachment_storage(get_attachment_settings())

            app.state.attachment_storage = attachment_storage

            try:
                yield
            finally:
                await attachment_storage.aclose()

        finally:
            await redis_client.aclose()

    finally:
        await engine.dispose()


def create_app() -> FastAPI:

    settings = get_settings()

    configure_logging()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        description=("Incident tracking and management platform for engineering and DevOps teams."),
        lifespan=lifespan,
    )

    app.add_middleware(ObservabilityMiddleware)

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(api_router)
    app.include_router(metrics_router)
    app.include_router(web_router)

    app.mount(
        "/static",
        StaticFiles(directory=PACKAGE_DIR / "static"),
        name="static",
    )

    return app


app = create_app()

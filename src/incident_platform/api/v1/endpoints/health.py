import asyncio
import logging

import asyncpg
from fastapi import APIRouter, Request, Response, status
from sqlalchemy.exc import SQLAlchemyError

from incident_platform.db.session import check_database

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/health",
    tags=["Health"],
)


@router.get(
    "/live",
    status_code=status.HTTP_200_OK,
)
async def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get(
    "/ready",
    responses={
        503: {
            "description": "Database unavailable",
        }
    },
)
async def readiness(
    request: Request,
    response: Response,
) -> dict[str, str]:

    try:
        await check_database(request.app.state.db_engine)
        await asyncio.wait_for(
            request.app.state.redis_client.ping(),
            timeout=2.0,
        )

    except (
        SQLAlchemyError,
        asyncpg.PostgresError,
        asyncpg.InterfaceError,
        OSError,
    ) as exc:
        logger.warning(
            "Database readiness check failed: %s",
            type(exc).__name__,
        )

        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

        return {
            "status": "not_ready",
            "database": "unavailable",
        }

    return {
        "status": "ready",
        "database": "available",
    }

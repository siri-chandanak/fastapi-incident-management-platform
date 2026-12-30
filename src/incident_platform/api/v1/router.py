from fastapi import APIRouter

from incident_platform.api.v1.endpoints import (
    auth,
    incidents,
    users,
)

api_router = APIRouter(
    prefix="/api/v1",
)

api_router.include_router(incidents.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)

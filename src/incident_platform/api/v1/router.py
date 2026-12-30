from fastapi import APIRouter

from incident_platform.api.v1.endpoints import incidents

api_router = APIRouter(
    prefix="/api/v1",
)

api_router.include_router(incidents.router)

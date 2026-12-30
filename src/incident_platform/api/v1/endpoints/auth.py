from fastapi import APIRouter, status

from incident_platform.api.dependencies import (
    UserServiceDependency,
)
from incident_platform.schemas.error import ErrorResponse
from incident_platform.schemas.user import (
    UserRegister,
    UserResponse,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
    responses={
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: UserRegister,
    service: UserServiceDependency,
) -> UserResponse:

    return await service.register(payload)

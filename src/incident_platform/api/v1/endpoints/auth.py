from fastapi import APIRouter, Response, status

from incident_platform.api.dependencies import (
    AuthServiceDependency,
    UserServiceDependency,
)
from incident_platform.schemas.auth import (
    LoginRequest,
    TokenResponse,
)
from incident_platform.schemas.error import ErrorResponse
from incident_platform.schemas.user import (
    UserRegister,
    UserResponse,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def register(
    payload: UserRegister,
    service: UserServiceDependency,
) -> UserResponse:

    return await service.register(payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def login(
    payload: LoginRequest,
    service: AuthServiceDependency,
    response: Response,
) -> TokenResponse:

    token = await service.login(payload)

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return token

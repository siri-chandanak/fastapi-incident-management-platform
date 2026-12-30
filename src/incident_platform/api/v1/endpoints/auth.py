from fastapi import APIRouter, BackgroundTasks, Response, status

from incident_platform.api.dependencies import (
    AuthServiceDependency,
    EmailServiceDependency,
    PasswordResetServiceDependency,
    UserServiceDependency,
)
from incident_platform.schemas.auth import (
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetResponse,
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


@router.post(
    "/password-reset",
    response_model=PasswordResetResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_password_reset(
    payload: PasswordResetRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    service: PasswordResetServiceDependency,
    email_service: EmailServiceDependency,
) -> PasswordResetResponse:
    delivery = await service.request_reset(payload)

    if delivery is not None:
        background_tasks.add_task(
            email_service.send_password_reset,
            delivery.email,
            delivery.token,
        )

    response.headers["Cache-Control"] = "no-store"

    return PasswordResetResponse(
        message=("If the account exists and is active, password reset instructions will be sent.")
    )


@router.post(
    "/password-reset/confirm",
    response_model=PasswordResetResponse,
    status_code=status.HTTP_200_OK,
)
async def confirm_password_reset(
    payload: PasswordResetConfirm,
    response: Response,
    background_tasks: BackgroundTasks,
    service: PasswordResetServiceDependency,
    email_service: EmailServiceDependency,
) -> PasswordResetResponse:
    recipient = await service.confirm_reset(payload)

    background_tasks.add_task(
        email_service.send_password_changed,
        recipient,
    )

    response.headers["Cache-Control"] = "no-store"

    return PasswordResetResponse(message=("Password reset successfully. Please log in again."))

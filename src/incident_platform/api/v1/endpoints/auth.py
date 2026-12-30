from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Response,
    status,
)

from incident_platform.api.dependencies import (
    AuthServiceDependency,
    EmailServiceDependency,
    PasswordResetServiceDependency,
    RateLimiterDependency,
    UserServiceDependency,
    limit_login_ip,
    limit_password_reset_confirm_ip,
    limit_password_reset_ip,
    limit_register_ip,
)
from incident_platform.core.rate_limit import (
    LOGIN_ACCOUNT,
    PASSWORD_RESET_ACCOUNT,
    REGISTER_ACCOUNT,
)
from incident_platform.schemas.auth import (
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetResponse,
    TokenResponse,
)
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
    dependencies=[Depends(limit_register_ip)],
)
async def register_user(
    payload: UserRegister,
    service: UserServiceDependency,
    rate_limiter: RateLimiterDependency,
) -> UserResponse:
    await rate_limiter.enforce(
        policy=REGISTER_ACCOUNT,
        identifier=payload.email,
    )

    return await service.register(payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_login_ip)],
)
async def login(
    payload: LoginRequest,
    response: Response,
    service: AuthServiceDependency,
    rate_limiter: RateLimiterDependency,
) -> TokenResponse:
    await rate_limiter.enforce(
        policy=LOGIN_ACCOUNT,
        identifier=payload.email,
    )

    token_response = await service.login(payload)

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return token_response


@router.post(
    "/password-reset",
    response_model=PasswordResetResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(limit_password_reset_ip)],
)
async def request_password_reset(
    payload: PasswordResetRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    service: PasswordResetServiceDependency,
    email_service: EmailServiceDependency,
    rate_limiter: RateLimiterDependency,
) -> PasswordResetResponse:
    await rate_limiter.enforce(
        policy=PASSWORD_RESET_ACCOUNT,
        identifier=payload.email,
    )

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
    dependencies=[Depends(limit_password_reset_confirm_ip)],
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

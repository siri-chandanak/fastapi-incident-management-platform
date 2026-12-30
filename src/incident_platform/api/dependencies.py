from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.config import get_email_settings
from incident_platform.core.enums import UserRole
from incident_platform.core.exceptions import (
    ForbiddenError,
    UnauthorizedError,
)
from incident_platform.core.rate_limit import (
    LOGIN_IP,
    PASSWORD_RESET_CONFIRM_IP,
    PASSWORD_RESET_IP,
    REGISTER_IP,
    RateLimiter,
    RateLimitPolicy,
)
from incident_platform.db.session import get_db_session
from incident_platform.models import User
from incident_platform.repositories.incident import (
    IncidentRepository,
)
from incident_platform.repositories.user import UserRepository
from incident_platform.services.auth import AuthService
from incident_platform.services.email import EmailService
from incident_platform.services.incident import (
    IncidentService,
)
from incident_platform.services.password_reset import (
    PasswordResetService,
)
from incident_platform.services.user import UserService
from incident_platform.services.user_admin import UserAdminService
from incident_platform.storage.local import (
    LocalAttachmentStorage,
)

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


bearer_scheme = HTTPBearer(
    auto_error=False,
    bearerFormat="JWT",
    scheme_name="JWTBearer",
)


BearerCredentials = Annotated[
    HTTPAuthorizationCredentials | None,
    Depends(bearer_scheme),
]


async def get_user_service(
    request: Request,
    session: DatabaseSession,
) -> UserService:

    repository = UserRepository(session)

    return UserService(
        session=session,
        repository=repository,
        password_manager=request.app.state.password_manager,
    )


UserServiceDependency = Annotated[
    UserService,
    Depends(get_user_service),
]


async def get_auth_service(
    request: Request,
    session: DatabaseSession,
) -> AuthService:

    repository = UserRepository(session)

    return AuthService(
        session=session,
        repository=repository,
        password_manager=request.app.state.password_manager,
        jwt_manager=request.app.state.jwt_manager,
        dummy_password_hash=request.app.state.dummy_password_hash,
    )


AuthServiceDependency = Annotated[
    AuthService,
    Depends(get_auth_service),
]


async def get_current_user(
    request: Request,
    session: DatabaseSession,
    credentials: BearerCredentials,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication required")

    jwt_manager = request.app.state.jwt_manager

    user_id, auth_version = jwt_manager.decode_access_claims(credentials.credentials)

    async with session.begin():
        repository = UserRepository(session)

        user = await repository.get_by_id(user_id)

        if user is None or not user.is_active or user.auth_version != auth_version:
            raise UnauthorizedError("Invalid or expired access token")

    return user


CurrentUser = Annotated[
    User,
    Depends(get_current_user),
]


def require_roles(*allowed_roles: UserRole):

    if not allowed_roles:
        raise ValueError("At least one allowed role is required")

    async def check_roles(
        user: CurrentUser,
    ) -> User:

        if not user.is_active or user.role not in allowed_roles:
            raise ForbiddenError("Insufficient permissions")

        return user

    return check_roles


AdministratorUser = Annotated[
    User,
    Depends(require_roles(UserRole.ADMINISTRATOR)),
]


EngineerOrAdministrator = Annotated[
    User,
    Depends(
        require_roles(
            UserRole.ENGINEER,
            UserRole.ADMINISTRATOR,
        )
    ),
]


async def get_user_admin_service(
    session: DatabaseSession,
) -> UserAdminService:

    repository = UserRepository(session)

    return UserAdminService(
        session=session,
        repository=repository,
    )


UserAdminServiceDependency = Annotated[
    UserAdminService,
    Depends(get_user_admin_service),
]


def get_password_reset_service(
    request: Request,
    session: DatabaseSession,
) -> PasswordResetService:
    return PasswordResetService(
        session=session,
        password_manager=(request.app.state.password_manager),
        settings=get_email_settings(),
    )


def get_email_service() -> EmailService:
    return EmailService(settings=get_email_settings())


PasswordResetServiceDependency = Annotated[
    PasswordResetService,
    Depends(get_password_reset_service),
]

EmailServiceDependency = Annotated[
    EmailService,
    Depends(get_email_service),
]


def get_rate_limiter(
    request: Request,
) -> RateLimiter:
    return request.app.state.rate_limiter


RateLimiterDependency = Annotated[
    RateLimiter,
    Depends(get_rate_limiter),
]


def require_ip_rate_limit(
    policy: RateLimitPolicy,
) -> Callable[
    [Request, RateLimiter],
    Awaitable[None],
]:
    async def check(
        request: Request,
        limiter: RateLimiterDependency,
    ) -> None:
        client_ip = request.client.host if request.client is not None else "unknown"

        await limiter.enforce(
            policy=policy,
            identifier=client_ip,
        )

    return check


async def get_incident_service(
    session: DatabaseSession,
) -> IncidentService:

    repository = IncidentRepository(session)

    return IncidentService(
        session=session,
        repository=repository,
    )


def get_attachment_storage(
    request: Request,
) -> LocalAttachmentStorage:

    return request.app.state.attachment_storage


AttachmentStorageDependency = Annotated[
    LocalAttachmentStorage,
    Depends(get_attachment_storage),
]


IncidentServiceDependency = Annotated[
    IncidentService,
    Depends(get_incident_service),
]


limit_register_ip = require_ip_rate_limit(REGISTER_IP)

limit_login_ip = require_ip_rate_limit(LOGIN_IP)

limit_password_reset_ip = require_ip_rate_limit(PASSWORD_RESET_IP)

limit_password_reset_confirm_ip = require_ip_rate_limit(PASSWORD_RESET_CONFIRM_IP)

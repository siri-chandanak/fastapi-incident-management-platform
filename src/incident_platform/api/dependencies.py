from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.core.enums import UserRole
from incident_platform.core.exceptions import (
    ForbiddenError,
    UnauthorizedError,
)
from incident_platform.db.session import get_db_session
from incident_platform.models import User
from incident_platform.repositories.user import UserRepository
from incident_platform.services.auth import AuthService
from incident_platform.services.user import UserService
from incident_platform.services.user_admin import UserAdminService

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

    user_id = jwt_manager.decode_access_token(credentials.credentials)

    repository = UserRepository(session)

    async with session.begin():
        user = await repository.get_by_id(user_id)

        if user is None or not user.is_active:
            raise UnauthorizedError("Invalid or inactive account")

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

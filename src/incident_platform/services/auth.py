from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.core.exceptions import UnauthorizedError
from incident_platform.core.jwt import JWTManager
from incident_platform.core.security import PasswordManager
from incident_platform.repositories.user import UserRepository
from incident_platform.schemas.auth import (
    LoginRequest,
    TokenResponse,
)


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        repository: UserRepository,
        password_manager: PasswordManager,
        jwt_manager: JWTManager,
        dummy_password_hash: str,
    ) -> None:
        self._session = session
        self._repository = repository
        self._password_manager = password_manager
        self._jwt_manager = jwt_manager
        self._dummy_password_hash = dummy_password_hash

    async def login(
        self,
        payload: LoginRequest,
    ) -> TokenResponse:
        email = payload.email
        password = payload.password.get_secret_value()

        async with self._session.begin():
            user = await self._repository.get_by_email(email)

            user_id = user.id if user is not None else None

            is_active = user.is_active if user is not None else False

            password_hash = user.password_hash if user is not None else self._dummy_password_hash

            auth_version = user.auth_version if user is not None else 0

        password_valid = await self._password_manager.verify_password(
            password,
            password_hash,
        )

        if user_id is None or not password_valid or not is_active:
            raise UnauthorizedError("Invalid email or password")

        access_token = self._jwt_manager.create_access_token(
            user_id=user_id,
            auth_version=auth_version,
        )

        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=self._jwt_manager.expires_in,
        )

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

        async with self._session.begin():
            user = await self._repository.get_by_email(payload.email)

            if user is None:
                user_id = None
                is_active = False
                password_hash = self._dummy_password_hash

            else:
                user_id = user.id
                is_active = user.is_active
                password_hash = user.password_hash

        password_valid = await self._password_manager.verify_password(
            payload.password.get_secret_value(),
            password_hash,
        )

        if not password_valid or not is_active or user_id is None:
            raise UnauthorizedError("Invalid email or password")

        access_token = self._jwt_manager.create_access_token(user_id)

        return TokenResponse(
            access_token=access_token,
            expires_in=self._jwt_manager.expires_in,
        )

from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.core.enums import UserRole
from incident_platform.core.exceptions import ConflictError
from incident_platform.core.security import PasswordManager
from incident_platform.repositories.user import UserRepository
from incident_platform.schemas.user import (
    UserRegister,
    UserResponse,
)


class UserService:
    def __init__(
        self,
        session: AsyncSession,
        repository: UserRepository,
        password_manager: PasswordManager,
    ) -> None:

        self._session = session
        self._repository = repository
        self._password_manager = password_manager

    async def register(
        self,
        payload: UserRegister,
    ) -> UserResponse:

        password_hash = await self._password_manager.hash_password(
            payload.password.get_secret_value()
        )

        async with self._session.begin():
            user = await self._repository.create(
                name=payload.name,
                email=payload.email,
                password_hash=password_hash,
                role=UserRole.REPORTER,
            )

            if user is None:
                raise ConflictError("Email is already registered")

            response = UserResponse.model_validate(user)

        return response

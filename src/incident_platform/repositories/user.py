from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.core.enums import UserRole
from incident_platform.models import User


class UserRepository:
    def __init__(
        self,
        session: AsyncSession,
    ) -> None:

        self._session = session

    async def get_by_id(
        self,
        user_id: UUID,
    ) -> User | None:

        return await self._session.get(
            User,
            user_id,
        )

    async def get_by_email(
        self,
        email: str,
    ) -> User | None:

        statement = select(User).where(User.email == email)

        result = await self._session.execute(statement)

        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        name: str,
        email: str,
        password_hash: str,
        role: UserRole,
    ) -> User | None:

        statement = (
            insert(User)
            .values(
                name=name,
                email=email,
                password_hash=password_hash,
                role=role,
            )
            .on_conflict_do_nothing(constraint="uq_users_email")
            .returning(User)
        )

        result = await self._session.execute(statement)

        return result.scalar_one_or_none()

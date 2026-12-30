from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.core.enums import UserRole
from incident_platform.models import User


class UserRepository:
    # Application-specific advisory lock identifier.
    ADMINISTRATION_LOCK_ID = 83170008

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

    async def get_by_id_fresh(
        self,
        user_id: UUID,
        *,
        for_update: bool = False,
    ) -> User | None:

        return await self._session.get(
            User,
            user_id,
            populate_existing=True,
            with_for_update=for_update,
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

    async def list_users(
        self,
        *,
        role: UserRole | None = None,
        is_active: bool | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[User]:

        statement = select(User)

        if role is not None:
            statement = statement.where(User.role == role)

        if is_active is not None:
            statement = statement.where(User.is_active == is_active)

        statement = (
            statement.order_by(
                User.created_at.desc(),
                User.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )

        result = await self._session.scalars(statement)

        return list(result.all())

    async def has_active_administrator(self) -> bool:

        statement = (
            select(User.id)
            .where(
                User.role == UserRole.ADMINISTRATOR,
                User.is_active.is_(True),
            )
            .limit(1)
        )

        result = await self._session.scalar(statement)

        return result is not None

    async def lock_user_administration(self) -> None:

        await self._session.execute(
            text(
                """
                SELECT pg_advisory_xact_lock(
                    CAST(:lock_id AS BIGINT)
                )
                """
            ),
            {
                "lock_id": self.ADMINISTRATION_LOCK_ID,
            },
        )

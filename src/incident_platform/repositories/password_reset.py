from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.models import PasswordResetToken


class PasswordResetRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        user_id: UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> PasswordResetToken:
        reset_token = PasswordResetToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )

        self._session.add(reset_token)
        await self._session.flush()

        return reset_token

    async def get_by_hash(
        self,
        token_hash: str,
    ) -> PasswordResetToken | None:
        statement = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)

        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def get_valid_user_id(
        self,
        token_hash: str,
    ) -> UUID | None:
        statement = select(PasswordResetToken.user_id).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > func.clock_timestamp(),
        )

        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def invalidate_other_tokens(
        self,
        user_id: UUID,
        consumed_token_id: UUID,
    ) -> None:
        statement = delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.id != consumed_token_id,
            PasswordResetToken.used_at.is_(None),
        )

        await self._session.execute(statement)

    async def database_now(self) -> datetime:
        result = await self._session.execute(select(func.clock_timestamp()))

        return result.scalar_one()

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.models import Comment


class CommentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, comment: Comment) -> Comment:
        self._session.add(comment)

        await self._session.flush()
        await self._session.refresh(comment)

        return comment

    async def get_by_id(
        self,
        incident_id: UUID,
        comment_id: UUID,
    ) -> Comment | None:

        statement = select(Comment).where(
            Comment.id == comment_id,
            Comment.incident_id == incident_id,
        )

        result = await self._session.execute(statement)

        return result.scalar_one_or_none()

    async def list_by_incident(
        self,
        incident_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Comment]:

        statement = (
            select(Comment)
            .where(Comment.incident_id == incident_id)
            .order_by(
                Comment.created_at.asc(),
                Comment.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )

        result = await self._session.scalars(statement)

        return list(result.all())

    async def delete(self, comment: Comment) -> None:
        await self._session.delete(comment)
        await self._session.flush()

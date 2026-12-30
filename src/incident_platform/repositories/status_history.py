from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.models import StatusHistory


class StatusHistoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        history: StatusHistory,
    ) -> StatusHistory:

        self._session.add(history)
        await self._session.flush()

        return history

    async def list_by_incident(
        self,
        incident_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StatusHistory]:

        statement = (
            select(StatusHistory)
            .where(StatusHistory.incident_id == incident_id)
            .order_by(
                StatusHistory.created_at.asc(),
                StatusHistory.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )

        result = await self._session.scalars(statement)

        return list(result.all())

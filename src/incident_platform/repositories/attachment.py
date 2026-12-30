from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.models import Attachment


class AttachmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        attachment: Attachment,
    ) -> Attachment:

        self._session.add(attachment)

        await self._session.flush()
        await self._session.refresh(attachment)

        return attachment

    async def get_by_id(
        self,
        incident_id: UUID,
        attachment_id: UUID,
    ) -> Attachment | None:

        statement = select(Attachment).where(
            Attachment.id == attachment_id,
            Attachment.incident_id == incident_id,
        )

        result = await self._session.execute(statement)

        return result.scalar_one_or_none()

    async def list_by_incident(
        self,
        incident_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Attachment]:

        statement = (
            select(Attachment)
            .where(Attachment.incident_id == incident_id)
            .order_by(
                Attachment.created_at.desc(),
                Attachment.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )

        result = await self._session.scalars(statement)

        return list(result.all())

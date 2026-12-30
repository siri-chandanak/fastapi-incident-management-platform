from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.core.enums import (
    IncidentSeverity,
    IncidentStatus,
)
from incident_platform.models import Incident


class IncidentRepository:
    def __init__(
        self,
        session: AsyncSession,
    ) -> None:

        self._session = session

    async def create(
        self,
        incident: Incident,
    ) -> Incident:

        self._session.add(incident)

        await self._session.flush()

        return incident

    async def get_by_id(
        self,
        incident_id: UUID,
        *,
        reporter_id: UUID | None = None,
        for_update: bool = False,
    ) -> Incident | None:

        statement = select(Incident).where(
            Incident.id == incident_id,
            Incident.deleted_at.is_(None),
        )

        if reporter_id is not None:
            statement = statement.where(Incident.reporter_id == reporter_id)

        if for_update:
            statement = statement.with_for_update()

        statement = statement.execution_options(populate_existing=True)

        result = await self._session.execute(statement)

        return result.scalar_one_or_none()

    async def list_incidents(
        self,
        *,
        reporter_id: UUID | None = None,
        severity: IncidentSeverity | None = None,
        incident_status: IncidentStatus | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Incident]:

        statement = select(Incident).where(Incident.deleted_at.is_(None))

        if reporter_id is not None:
            statement = statement.where(Incident.reporter_id == reporter_id)

        if severity is not None:
            statement = statement.where(Incident.severity == severity)

        if incident_status is not None:
            statement = statement.where(Incident.status == incident_status)

        statement = (
            statement.order_by(
                Incident.created_at.desc(),
                Incident.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )

        result = await self._session.scalars(statement)

        return list(result.all())

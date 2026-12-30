from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.models import Incident
from incident_platform.schemas.incident import IncidentFilters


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
        filters: IncidentFilters,
        reporter_scope: UUID | None = None,
    ) -> tuple[list[Incident], bool]:

        statement = select(Incident).where(Incident.deleted_at.is_(None))

        # Mandatory authorization scope.
        if reporter_scope is not None:
            statement = statement.where(Incident.reporter_id == reporter_scope)

        # Optional user-supplied filters.
        if filters.reporter_id is not None:
            statement = statement.where(Incident.reporter_id == filters.reporter_id)

        if filters.severity is not None:
            statement = statement.where(Incident.severity == filters.severity)

        if filters.status is not None:
            statement = statement.where(Incident.status == filters.status)

        if filters.assignee_id is not None:
            statement = statement.where(Incident.assignee_id == filters.assignee_id)

        if filters.unassigned is True:
            statement = statement.where(Incident.assignee_id.is_(None))

        elif filters.unassigned is False:
            statement = statement.where(Incident.assignee_id.is_not(None))

        if filters.created_from is not None:
            statement = statement.where(Incident.created_at >= filters.created_from)

        if filters.created_to is not None:
            statement = statement.where(Incident.created_at < filters.created_to)

        if filters.q is not None:
            statement = statement.where(
                or_(
                    Incident.title.icontains(
                        filters.q,
                        autoescape=True,
                    ),
                    Incident.description.icontains(
                        filters.q,
                        autoescape=True,
                    ),
                )
            )

        if filters.before_created_at is not None and filters.before_id is not None:
            statement = statement.where(
                or_(
                    Incident.created_at < filters.before_created_at,
                    and_(
                        Incident.created_at == filters.before_created_at,
                        Incident.id < filters.before_id,
                    ),
                )
            )

        statement = (
            statement.order_by(
                Incident.created_at.desc(),
                Incident.id.desc(),
            )
            .offset(filters.offset)
            .limit(filters.limit + 1)
        )

        result = await self._session.scalars(statement)

        incidents = list(result.all())

        has_more = len(incidents) > filters.limit

        return incidents[: filters.limit], has_more

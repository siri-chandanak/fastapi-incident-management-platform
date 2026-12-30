from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Query,
    Request,
    Response,
    status,
)

from incident_platform.api.dependencies import (
    AdministratorUser,
    CurrentUser,
)
from incident_platform.core.enums import (
    IncidentSeverity,
    IncidentStatus,
)
from incident_platform.core.exceptions import (
    ForbiddenError,
    ResourceNotFoundError,
)
from incident_platform.core.permissions import (
    can_edit_incident,
    can_view_incident,
)
from incident_platform.models import User
from incident_platform.schemas.error import ErrorResponse
from incident_platform.schemas.incident import (
    IncidentCreate,
    IncidentResponse,
    IncidentUpdate,
)

router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


def get_store(
    request: Request,
) -> dict[UUID, IncidentResponse]:

    return request.app.state.incidents


def get_visible_incident(
    incidents: dict[UUID, IncidentResponse],
    incident_id: UUID,
    user: User,
) -> IncidentResponse:

    incident = incidents.get(incident_id)

    if incident is None:
        raise ResourceNotFoundError("Incident not found")

    if not can_view_incident(
        user,
        reporter_id=incident.reporter_id,
    ):
        raise ResourceNotFoundError("Incident not found")

    return incident


def require_incident_edit_permission(
    user: User,
    incident: IncidentResponse,
) -> None:

    if not can_edit_incident(
        user,
        reporter_id=incident.reporter_id,
        assignee_id=incident.assignee_id,
        status=incident.status,
    ):
        raise ForbiddenError("You cannot modify this incident")


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_incident(
    payload: IncidentCreate,
    request: Request,
    user: CurrentUser,
) -> IncidentResponse:

    incidents = get_store(request)

    now = datetime.now(UTC)

    incident = IncidentResponse(
        id=uuid4(),
        title=payload.title,
        description=payload.description,
        severity=payload.severity,
        status=IncidentStatus.OPEN,
        reporter_id=user.id,
        assignee_id=None,
        created_at=now,
        updated_at=now,
    )

    incidents[incident.id] = incident

    return incident


@router.get(
    "",
    response_model=list[IncidentResponse],
)
@router.get(
    "",
    response_model=list[IncidentResponse],
)
async def list_incidents(
    request: Request,
    user: CurrentUser,
    severity: IncidentSeverity | None = None,
    incident_status: Annotated[
        IncidentStatus | None,
        Query(alias="status"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[IncidentResponse]:

    incidents = [
        incident
        for incident in get_store(request).values()
        if can_view_incident(
            user,
            reporter_id=incident.reporter_id,
        )
    ]

    if severity is not None:
        incidents = [incident for incident in incidents if incident.severity == severity]

    if incident_status is not None:
        incidents = [incident for incident in incidents if incident.status == incident_status]

    incidents.sort(
        key=lambda incident: (
            incident.created_at,
            incident.id,
        ),
        reverse=True,
    )

    return incidents[offset : offset + limit]


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
)
async def get_incident(
    incident_id: UUID,
    request: Request,
    user: CurrentUser,
) -> IncidentResponse:

    return get_visible_incident(
        get_store(request),
        incident_id,
        user,
    )


@router.put(
    "/{incident_id}",
    response_model=IncidentResponse,
)
async def replace_incident(
    incident_id: UUID,
    payload: IncidentCreate,
    request: Request,
    user: CurrentUser,
) -> IncidentResponse:

    incidents = get_store(request)

    existing = get_visible_incident(
        incidents,
        incident_id,
        user,
    )

    require_incident_edit_permission(
        user,
        existing,
    )

    updated = existing.model_copy(
        update={
            **payload.model_dump(),
            "updated_at": datetime.now(UTC),
        }
    )

    incidents[incident_id] = updated

    return updated


@router.patch(
    "/{incident_id}",
    response_model=IncidentResponse,
)
async def update_incident(
    incident_id: UUID,
    payload: IncidentUpdate,
    request: Request,
    user: CurrentUser,
) -> IncidentResponse:

    incidents = get_store(request)

    existing = get_visible_incident(
        incidents,
        incident_id,
        user,
    )

    require_incident_edit_permission(
        user,
        existing,
    )

    changes = payload.model_dump(
        exclude_unset=True,
    )

    updated = existing.model_copy(
        update={
            **changes,
            "updated_at": datetime.now(UTC),
        }
    )

    incidents[incident_id] = updated

    return updated


@router.delete(
    "/{incident_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_incident(
    incident_id: UUID,
    request: Request,
    administrator: AdministratorUser,
) -> Response:

    incidents = get_store(request)

    get_visible_incident(
        incidents,
        incident_id,
        administrator,
    )

    del incidents[incident_id]

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
    )

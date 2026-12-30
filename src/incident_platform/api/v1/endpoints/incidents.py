from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request, Response, status

from incident_platform.core.enums import (
    IncidentSeverity,
    IncidentStatus,
)
from incident_platform.core.exceptions import ResourceNotFoundError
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
        422: {"model": ErrorResponse},
    },
)


def get_store(
    request: Request,
) -> dict[UUID, IncidentResponse]:
    return request.app.state.incidents


def get_incident_or_raise(
    incidents: dict[UUID, IncidentResponse],
    incident_id: UUID,
) -> IncidentResponse:

    incident = incidents.get(incident_id)

    if incident is None:
        raise ResourceNotFoundError(f"Incident {incident_id} not found")

    return incident


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_incident(
    payload: IncidentCreate,
    request: Request,
) -> IncidentResponse:

    incidents = get_store(request)
    now = datetime.now(UTC)

    incident = IncidentResponse(
        id=uuid4(),
        title=payload.title,
        description=payload.description,
        severity=payload.severity,
        status=IncidentStatus.OPEN,
        created_at=now,
        updated_at=now,
    )

    incidents[incident.id] = incident

    return incident


@router.get(
    "",
    response_model=list[IncidentResponse],
)
async def list_incidents(
    request: Request,
    severity: IncidentSeverity | None = None,
    incident_status: Annotated[
        IncidentStatus | None,
        Query(alias="status"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[IncidentResponse]:

    incidents = list(get_store(request).values())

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
    responses={404: {"model": ErrorResponse}},
)
async def get_incident(
    incident_id: UUID,
    request: Request,
) -> IncidentResponse:

    return get_incident_or_raise(
        get_store(request),
        incident_id,
    )


@router.put(
    "/{incident_id}",
    response_model=IncidentResponse,
    responses={404: {"model": ErrorResponse}},
)
async def replace_incident(
    incident_id: UUID,
    payload: IncidentCreate,
    request: Request,
) -> IncidentResponse:

    incidents = get_store(request)

    existing = get_incident_or_raise(
        incidents,
        incident_id,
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
    responses={404: {"model": ErrorResponse}},
)
async def update_incident(
    incident_id: UUID,
    payload: IncidentUpdate,
    request: Request,
) -> IncidentResponse:

    incidents = get_store(request)

    existing = get_incident_or_raise(
        incidents,
        incident_id,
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
    responses={404: {"model": ErrorResponse}},
)
async def delete_incident(
    incident_id: UUID,
    request: Request,
) -> Response:

    incidents = get_store(request)

    get_incident_or_raise(
        incidents,
        incident_id,
    )

    del incidents[incident_id]

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
    )

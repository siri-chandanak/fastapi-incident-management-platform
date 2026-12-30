from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from incident_platform.api.dependencies import (
    AdministratorUser,
    CurrentUser,
    IncidentServiceDependency,
)
from incident_platform.core.enums import (
    IncidentSeverity,
    IncidentStatus,
)
from incident_platform.schemas.error import ErrorResponse
from incident_platform.schemas.incident import (
    IncidentAssignmentUpdate,
    IncidentCreate,
    IncidentResponse,
    IncidentStatusUpdate,
    IncidentUpdate,
)
from incident_platform.schemas.status_history import (
    StatusHistoryResponse,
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


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_incident(
    payload: IncidentCreate,
    user: CurrentUser,
    service: IncidentServiceDependency,
) -> IncidentResponse:

    return await service.create_incident(
        actor_id=user.id,
        payload=payload,
    )


@router.get(
    "",
    response_model=list[IncidentResponse],
)
async def list_incidents(
    user: CurrentUser,
    service: IncidentServiceDependency,
    severity: IncidentSeverity | None = None,
    incident_status: Annotated[
        IncidentStatus | None,
        Query(alias="status"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[IncidentResponse]:

    return await service.list_incidents(
        actor_id=user.id,
        severity=severity,
        incident_status=incident_status,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
)
async def get_incident(
    incident_id: UUID,
    user: CurrentUser,
    service: IncidentServiceDependency,
) -> IncidentResponse:

    return await service.get_incident(
        actor_id=user.id,
        incident_id=incident_id,
    )


@router.put(
    "/{incident_id}",
    response_model=IncidentResponse,
)
async def replace_incident(
    incident_id: UUID,
    payload: IncidentCreate,
    user: CurrentUser,
    service: IncidentServiceDependency,
) -> IncidentResponse:

    return await service.replace_incident(
        actor_id=user.id,
        incident_id=incident_id,
        payload=payload,
    )


@router.patch(
    "/{incident_id}",
    response_model=IncidentResponse,
)
async def update_incident(
    incident_id: UUID,
    payload: IncidentUpdate,
    user: CurrentUser,
    service: IncidentServiceDependency,
) -> IncidentResponse:

    return await service.update_incident(
        actor_id=user.id,
        incident_id=incident_id,
        payload=payload,
    )


@router.delete(
    "/{incident_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_incident(
    incident_id: UUID,
    administrator: AdministratorUser,
    service: IncidentServiceDependency,
) -> Response:

    await service.delete_incident(
        actor_id=administrator.id,
        incident_id=incident_id,
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
    )


@router.patch(
    "/{incident_id}/assignment",
    response_model=IncidentResponse,
    responses={
        409: {"model": ErrorResponse},
    },
)
async def assign_incident(
    incident_id: UUID,
    payload: IncidentAssignmentUpdate,
    administrator: AdministratorUser,
    service: IncidentServiceDependency,
) -> IncidentResponse:

    return await service.assign_incident(
        actor_id=administrator.id,
        incident_id=incident_id,
        payload=payload,
    )


@router.patch(
    "/{incident_id}/status",
    response_model=IncidentResponse,
    responses={
        409: {"model": ErrorResponse},
    },
)
async def change_incident_status(
    incident_id: UUID,
    payload: IncidentStatusUpdate,
    user: CurrentUser,
    service: IncidentServiceDependency,
) -> IncidentResponse:

    return await service.change_status(
        actor_id=user.id,
        incident_id=incident_id,
        payload=payload,
    )


@router.get(
    "/{incident_id}/history",
    response_model=list[StatusHistoryResponse],
)
async def list_incident_history(
    incident_id: UUID,
    user: CurrentUser,
    service: IncidentServiceDependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[StatusHistoryResponse]:

    return await service.list_status_history(
        actor_id=user.id,
        incident_id=incident_id,
        limit=limit,
        offset=offset,
    )

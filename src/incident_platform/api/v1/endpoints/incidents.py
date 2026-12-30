from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Query,
    Response,
    UploadFile,
    status,
)

from incident_platform.api.dependencies import (
    AdministratorUser,
    AttachmentStorageDependency,
    CurrentUser,
    EmailServiceDependency,
    IncidentServiceDependency,
)
from incident_platform.schemas.attachment import (
    AttachmentResponse,
)
from incident_platform.schemas.comment import (
    CommentCreate,
    CommentResponse,
    CommentUpdate,
)
from incident_platform.schemas.error import ErrorResponse
from incident_platform.schemas.incident import (
    IncidentAssignmentUpdate,
    IncidentCreate,
    IncidentFilters,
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
    response: Response,
    filters: Annotated[IncidentFilters, Query()],
) -> list[IncidentResponse]:

    incidents, has_more = await service.list_incidents(
        actor_id=user.id,
        filters=filters,
    )

    response.headers["X-Has-More"] = "true" if has_more else "false"

    if has_more and incidents:
        last_incident = incidents[-1]

        response.headers["X-Next-Before-Created-At"] = last_incident.created_at.isoformat()

        response.headers["X-Next-Before-Id"] = str(last_incident.id)

        if filters.before_id is None:
            response.headers["X-Next-Offset"] = str(filters.offset + filters.limit)

    return incidents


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
    background_tasks: BackgroundTasks,
    email_service: EmailServiceDependency,
) -> IncidentResponse:

    incident, notifications = await service.assign_incident(
        actor_id=administrator.id,
        incident_id=incident_id,
        payload=payload,
    )

    for notification in notifications:
        background_tasks.add_task(
            email_service.send_incident_notification,
            notification,
        )

    return incident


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
    background_tasks: BackgroundTasks,
    email_service: EmailServiceDependency,
) -> IncidentResponse:

    incident, notifications = await service.change_status(
        actor_id=user.id,
        incident_id=incident_id,
        payload=payload,
    )

    for notification in notifications:
        background_tasks.add_task(
            email_service.send_incident_notification,
            notification,
        )

    return incident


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


@router.post(
    "/{incident_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment(
    incident_id: UUID,
    payload: CommentCreate,
    user: CurrentUser,
    service: IncidentServiceDependency,
) -> CommentResponse:

    return await service.create_comment(
        actor_id=user.id,
        incident_id=incident_id,
        payload=payload,
    )


@router.get(
    "/{incident_id}/comments",
    response_model=list[CommentResponse],
)
async def list_comments(
    incident_id: UUID,
    user: CurrentUser,
    service: IncidentServiceDependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[CommentResponse]:

    return await service.list_comments(
        actor_id=user.id,
        incident_id=incident_id,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/{incident_id}/comments/{comment_id}",
    response_model=CommentResponse,
)
async def update_comment(
    incident_id: UUID,
    comment_id: UUID,
    payload: CommentUpdate,
    user: CurrentUser,
    service: IncidentServiceDependency,
) -> CommentResponse:

    return await service.update_comment(
        actor_id=user.id,
        incident_id=incident_id,
        comment_id=comment_id,
        payload=payload,
    )


@router.delete(
    "/{incident_id}/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_comment(
    incident_id: UUID,
    comment_id: UUID,
    user: CurrentUser,
    service: IncidentServiceDependency,
) -> Response:

    await service.delete_comment(
        actor_id=user.id,
        incident_id=incident_id,
        comment_id=comment_id,
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
    )


@router.post(
    "/{incident_id}/attachments",
    response_model=AttachmentResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def upload_attachment(
    incident_id: UUID,
    user: CurrentUser,
    service: IncidentServiceDependency,
    storage: AttachmentStorageDependency,
    file: Annotated[UploadFile, File()],
) -> AttachmentResponse:

    return await service.upload_attachment(
        actor_id=user.id,
        incident_id=incident_id,
        file=file.file,
        filename=file.filename,
        content_type=file.content_type,
        storage=storage,
    )


@router.get(
    "/{incident_id}/attachments",
    response_model=list[AttachmentResponse],
)
async def list_attachments(
    incident_id: UUID,
    user: CurrentUser,
    service: IncidentServiceDependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AttachmentResponse]:

    return await service.list_attachments(
        actor_id=user.id,
        incident_id=incident_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{incident_id}/attachments/{attachment_id}/download",
    response_class=Response,
)
async def download_attachment(
    incident_id: UUID,
    attachment_id: UUID,
    user: CurrentUser,
    service: IncidentServiceDependency,
    storage: AttachmentStorageDependency,
) -> Response:

    attachment, object_key = await service.get_attachment_download(
        actor_id=user.id,
        incident_id=incident_id,
        attachment_id=attachment_id,
    )

    data = await storage.read(object_key)

    filename = quote(
        attachment.original_filename,
        safe="",
    )

    return Response(
        content=data,
        media_type=attachment.content_type,
        headers={
            "Content-Disposition": (f"attachment; filename*=UTF-8''{filename}"),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )

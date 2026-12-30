import logging
from datetime import UTC, datetime
from typing import BinaryIO
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.core.enums import (
    IncidentStatus,
    UserRole,
)
from incident_platform.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    ResourceNotFoundError,
    UnauthorizedError,
)
from incident_platform.core.permissions import (
    can_assign_incident,
    can_change_incident_status,
    can_delete_incident,
    can_edit_incident,
    can_view_incident,
)
from incident_platform.core.transitions import (
    validate_status_transition,
)
from incident_platform.models import (
    Attachment,
    Comment,
    Incident,
    StatusHistory,
    User,
)
from incident_platform.repositories.attachment import (
    AttachmentRepository,
)
from incident_platform.repositories.comment import (
    CommentRepository,
)
from incident_platform.repositories.incident import (
    IncidentRepository,
)
from incident_platform.repositories.status_history import (
    StatusHistoryRepository,
)
from incident_platform.repositories.user import UserRepository
from incident_platform.schemas.attachment import (
    AttachmentResponse,
)
from incident_platform.schemas.comment import (
    CommentCreate,
    CommentResponse,
    CommentUpdate,
)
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
from incident_platform.services.notifications import (
    IncidentNotification,
)
from incident_platform.storage.base import AttachmentStorage

logger = logging.getLogger(__name__)


class IncidentService:
    def __init__(
        self,
        session: AsyncSession,
        repository: IncidentRepository,
    ) -> None:

        self._session = session
        self._repository = repository
        self._users = UserRepository(session)

    async def _get_actor(
        self,
        actor_id: UUID,
        *,
        for_update: bool = False,
    ) -> User:

        user = await self._users.get_by_id_fresh(
            actor_id,
            for_update=for_update,
        )

        if user is None or not user.is_active:
            raise UnauthorizedError("Invalid or inactive account")

        return user

    @staticmethod
    def _reporter_scope(
        user: User,
    ) -> UUID | None:

        if user.role == UserRole.REPORTER:
            return user.id

        if user.role in {
            UserRole.ADMINISTRATOR,
            UserRole.ENGINEER,
        }:
            return None

        raise ForbiddenError("Insufficient permissions")

    async def _get_visible_incident(
        self,
        incident_id: UUID,
        user: User,
        *,
        for_update: bool = False,
    ) -> Incident:

        incident = await self._repository.get_by_id(
            incident_id,
            reporter_id=self._reporter_scope(user),
            for_update=for_update,
        )

        if incident is None:
            raise ResourceNotFoundError("Incident not found")

        if not can_view_incident(
            user,
            reporter_id=incident.reporter_id,
        ):
            raise ResourceNotFoundError("Incident not found")

        return incident

    @staticmethod
    def _require_edit_permission(
        user: User,
        incident: Incident,
    ) -> None:

        if not can_edit_incident(
            user,
            reporter_id=incident.reporter_id,
            assignee_id=incident.assignee_id,
            status=incident.status,
        ):
            raise ForbiddenError("You cannot modify this incident")

    async def create_incident(
        self,
        actor_id: UUID,
        payload: IncidentCreate,
    ) -> IncidentResponse:

        async with self._session.begin():
            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            self._reporter_scope(actor)

            incident = Incident(
                title=payload.title,
                description=payload.description,
                severity=payload.severity,
                status=IncidentStatus.OPEN,
                reporter_id=actor.id,
                assignee_id=None,
            )

            incident = await self._repository.create(incident)

            initial_history = StatusHistory(
                incident_id=incident.id,
                changed_by=actor.id,
                old_status=None,
                new_status=IncidentStatus.OPEN,
                reason="Incident reported",
            )

            self._session.add(initial_history)

            await self._session.flush()
            await self._session.refresh(incident)

            response = IncidentResponse.model_validate(incident)

        return response

    async def list_incidents(
        self,
        actor_id: UUID,
        *,
        filters: IncidentFilters,
    ) -> tuple[list[IncidentResponse], bool]:

        async with self._session.begin():
            actor = await self._get_actor(actor_id)

            incidents, has_more = await self._repository.list_incidents(
                filters=filters,
                reporter_scope=self._reporter_scope(actor),
            )

            response = [IncidentResponse.model_validate(incident) for incident in incidents]

        return response, has_more

    async def get_incident(
        self,
        actor_id: UUID,
        incident_id: UUID,
    ) -> IncidentResponse:

        async with self._session.begin():
            actor = await self._get_actor(actor_id)

            incident = await self._get_visible_incident(
                incident_id,
                actor,
            )

            response = IncidentResponse.model_validate(incident)

        return response

    async def replace_incident(
        self,
        actor_id: UUID,
        incident_id: UUID,
        payload: IncidentCreate,
    ) -> IncidentResponse:

        async with self._session.begin():
            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            incident = await self._get_visible_incident(
                incident_id,
                actor,
                for_update=True,
            )

            self._require_edit_permission(
                actor,
                incident,
            )

            incident.title = payload.title
            incident.description = payload.description
            incident.severity = payload.severity

            await self._session.flush()
            await self._session.refresh(incident)

            response = IncidentResponse.model_validate(incident)

        return response

    async def update_incident(
        self,
        actor_id: UUID,
        incident_id: UUID,
        payload: IncidentUpdate,
    ) -> IncidentResponse:

        async with self._session.begin():
            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            incident = await self._get_visible_incident(
                incident_id,
                actor,
                for_update=True,
            )

            self._require_edit_permission(
                actor,
                incident,
            )

            changes = payload.model_dump(exclude_unset=True)

            for field, value in changes.items():
                setattr(
                    incident,
                    field,
                    value,
                )

            await self._session.flush()
            await self._session.refresh(incident)

            response = IncidentResponse.model_validate(incident)

        return response

    async def delete_incident(
        self,
        actor_id: UUID,
        incident_id: UUID,
    ) -> None:

        async with self._session.begin():
            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            if not can_delete_incident(actor):
                raise ForbiddenError("Administrator permissions required")

            incident = await self._get_visible_incident(
                incident_id,
                actor,
                for_update=True,
            )

            incident.deleted_at = datetime.now(UTC)

            await self._session.flush()

    async def assign_incident(
        self,
        actor_id: UUID,
        incident_id: UUID,
        payload: IncidentAssignmentUpdate,
    ) -> tuple[IncidentResponse, list[IncidentNotification]]:

        async with self._session.begin():
            # Coordinate with Step 8 user administration.
            await self._users.lock_user_administration()

            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            if not can_assign_incident(actor):
                raise ForbiddenError("Administrator permissions required")

            if payload.assignee_id is not None:
                engineer = await self._users.get_by_id_fresh(
                    payload.assignee_id,
                    for_update=True,
                )

                if engineer is None:
                    raise ResourceNotFoundError("Engineer not found")

                if engineer.role != UserRole.ENGINEER or not engineer.is_active:
                    raise ConflictError("Assignee must be an active engineer")

            incident = await self._get_visible_incident(
                incident_id,
                actor,
                for_update=True,
            )

            if incident.status in {
                IncidentStatus.RESOLVED,
                IncidentStatus.CLOSED,
            }:
                raise ConflictError("Cannot change assignment of a resolved or closed incident")

            previous_assignee_id = incident.assignee_id
            incident.assignee_id = payload.assignee_id

            await self._session.flush()
            await self._session.refresh(incident)

            response = IncidentResponse.model_validate(incident)

            notifications: list[IncidentNotification] = []

            if previous_assignee_id != incident.assignee_id:
                notifications = await self._build_notifications(
                    incident_id=incident.id,
                    actor_id=actor.id,
                    recipient_ids={
                        incident.reporter_id,
                        previous_assignee_id,
                        incident.assignee_id,
                    },
                    subject="Incident assignment updated",
                    message=(
                        "The engineer assignment for an incident associated with you has changed."
                    ),
                )

        return response, notifications

    async def change_status(
        self,
        actor_id: UUID,
        incident_id: UUID,
        payload: IncidentStatusUpdate,
    ) -> tuple[IncidentResponse, list[IncidentNotification]]:

        async with self._session.begin():
            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            incident = await self._get_visible_incident(
                incident_id,
                actor,
                for_update=True,
            )

            if not can_change_incident_status(
                actor,
                assignee_id=incident.assignee_id,
            ):
                raise ForbiddenError("You cannot change this incident's status")

            validate_status_transition(
                current_status=incident.status,
                new_status=payload.status,
                role=actor.role,
            )

            previous_status = incident.status

            now = await self._session.scalar(select(func.clock_timestamp()))

            incident.status = payload.status
            incident.updated_at = now

            history_repository = StatusHistoryRepository(self._session)

            await history_repository.create(
                StatusHistory(
                    incident_id=incident.id,
                    changed_by=actor.id,
                    old_status=previous_status,
                    new_status=payload.status,
                    reason=payload.reason,
                    created_at=now,
                )
            )

            await self._session.flush()
            await self._session.refresh(incident)

            response = IncidentResponse.model_validate(incident)

            notifications = await self._build_notifications(
                incident_id=incident.id,
                actor_id=actor.id,
                recipient_ids={
                    incident.reporter_id,
                    incident.assignee_id,
                },
                subject="Incident status updated",
                message=(
                    f"Incident status changed from "
                    f"{previous_status.value} "
                    f"to {incident.status.value}."
                ),
            )

        return response, notifications

    async def list_status_history(
        self,
        actor_id: UUID,
        incident_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[StatusHistoryResponse]:

        async with self._session.begin():
            actor = await self._get_actor(actor_id)

            await self._get_visible_incident(
                incident_id,
                actor,
            )

            repository = StatusHistoryRepository(self._session)

            history = await repository.list_by_incident(
                incident_id,
                limit=limit,
                offset=offset,
            )

            response = [StatusHistoryResponse.model_validate(item) for item in history]

        return response

    async def create_comment(
        self,
        actor_id: UUID,
        incident_id: UUID,
        payload: CommentCreate,
    ) -> CommentResponse:

        async with self._session.begin():
            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            await self._get_visible_incident(
                incident_id,
                actor,
                for_update=True,
            )

            repository = CommentRepository(self._session)

            comment = await repository.create(
                Comment(
                    incident_id=incident_id,
                    user_id=actor.id,
                    content=payload.content,
                )
            )

            response = CommentResponse.model_validate(comment)

        return response

    async def list_comments(
        self,
        actor_id: UUID,
        incident_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[CommentResponse]:

        async with self._session.begin():
            actor = await self._get_actor(actor_id)

            await self._get_visible_incident(
                incident_id,
                actor,
            )

            repository = CommentRepository(self._session)

            comments = await repository.list_by_incident(
                incident_id,
                limit=limit,
                offset=offset,
            )

            response = [CommentResponse.model_validate(comment) for comment in comments]

        return response

    async def _get_editable_comment(
        self,
        actor: User,
        incident_id: UUID,
        comment_id: UUID,
    ) -> Comment:

        await self._get_visible_incident(
            incident_id,
            actor,
            for_update=True,
        )

        repository = CommentRepository(self._session)

        comment = await repository.get_by_id(
            incident_id,
            comment_id,
        )

        if comment is None:
            raise ResourceNotFoundError("Comment not found")

        if actor.role != UserRole.ADMINISTRATOR and comment.user_id != actor.id:
            raise ForbiddenError("You cannot modify this comment")

        return comment

    async def update_comment(
        self,
        actor_id: UUID,
        incident_id: UUID,
        comment_id: UUID,
        payload: CommentUpdate,
    ) -> CommentResponse:

        async with self._session.begin():
            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            comment = await self._get_editable_comment(
                actor,
                incident_id,
                comment_id,
            )

            comment.content = payload.content

            await self._session.flush()
            await self._session.refresh(comment)

            response = CommentResponse.model_validate(comment)

        return response

    async def delete_comment(
        self,
        actor_id: UUID,
        incident_id: UUID,
        comment_id: UUID,
    ) -> None:

        async with self._session.begin():
            actor = await self._get_actor(
                actor_id,
                for_update=True,
            )

            comment = await self._get_editable_comment(
                actor,
                incident_id,
                comment_id,
            )

            repository = CommentRepository(self._session)

            await repository.delete(comment)

    async def upload_attachment(
        self,
        actor_id: UUID,
        incident_id: UUID,
        *,
        file: BinaryIO,
        filename: str | None,
        content_type: str | None,
        storage: AttachmentStorage,
    ) -> AttachmentResponse:

        # Check permission before expensive image processing.
        async with self._session.begin():
            actor = await self._get_actor(actor_id)

            await self._get_visible_incident(
                incident_id,
                actor,
            )

        screenshot = await storage.prepare(
            file,
            filename,
            content_type,
        )

        attachment_id = uuid4()

        object_key = f"incidents/{incident_id}/{attachment_id}{screenshot.extension}"

        await storage.write(
            object_key,
            screenshot.data,
            screenshot.content_type,
        )

        commit_started = False

        try:
            async with self._session.begin():
                # Revalidate authorization after file processing.
                actor = await self._get_actor(
                    actor_id,
                    for_update=True,
                )

                await self._get_visible_incident(
                    incident_id,
                    actor,
                    for_update=True,
                )

                repository = AttachmentRepository(self._session)

                attachment = await repository.create(
                    Attachment(
                        id=attachment_id,
                        incident_id=incident_id,
                        uploaded_by=actor.id,
                        original_filename=screenshot.filename,
                        object_key=object_key,
                        content_type=screenshot.content_type,
                        size_bytes=screenshot.size_bytes,
                    )
                )

                response = AttachmentResponse.model_validate(attachment)

                commit_started = True

        except Exception:
            # Compensate after a known pre-commit failure.
            if not commit_started:
                try:
                    await storage.delete(object_key)

                except (OSError, AppError):
                    logger.warning("Attachment cleanup failed")

            # A failed commit acknowledgement can have an
            # uncertain outcome. Preserve the file for reconciliation.
            else:
                logger.warning("Attachment transaction outcome is uncertain")

            raise

        return response

    async def list_attachments(
        self,
        actor_id: UUID,
        incident_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[AttachmentResponse]:

        async with self._session.begin():
            actor = await self._get_actor(actor_id)

            await self._get_visible_incident(
                incident_id,
                actor,
            )

            repository = AttachmentRepository(self._session)

            attachments = await repository.list_by_incident(
                incident_id,
                limit=limit,
                offset=offset,
            )

            response = [AttachmentResponse.model_validate(attachment) for attachment in attachments]

        return response

    async def get_attachment_download(
        self,
        actor_id: UUID,
        incident_id: UUID,
        attachment_id: UUID,
    ) -> tuple[AttachmentResponse, str]:

        async with self._session.begin():
            actor = await self._get_actor(actor_id)

            await self._get_visible_incident(
                incident_id,
                actor,
            )

            repository = AttachmentRepository(self._session)

            attachment = await repository.get_by_id(
                incident_id,
                attachment_id,
            )

            if attachment is None:
                raise ResourceNotFoundError("Attachment not found")

            response = AttachmentResponse.model_validate(attachment)

            object_key = attachment.object_key

        return response, object_key

    async def _build_notifications(
        self,
        *,
        incident_id: UUID,
        actor_id: UUID,
        recipient_ids: set[UUID | None],
        subject: str,
        message: str,
    ) -> list[IncidentNotification]:

        eligible_ids = {
            user_id for user_id in recipient_ids if user_id is not None and user_id != actor_id
        }

        if not eligible_ids:
            return []

        result = await self._session.scalars(
            select(User.email).where(
                User.id.in_(eligible_ids),
                User.is_active.is_(True),
            )
        )

        return [
            IncidentNotification(
                recipient=email,
                incident_id=incident_id,
                subject=subject,
                message=message,
            )
            for email in sorted(set(result.all()))
        ]

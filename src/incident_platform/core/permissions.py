from uuid import UUID

from incident_platform.core.enums import (
    IncidentStatus,
    UserRole,
)
from incident_platform.models import User


def can_view_incident(
    user: User,
    *,
    reporter_id: UUID,
) -> bool:

    if not user.is_active:
        return False

    if user.role in {
        UserRole.ADMINISTRATOR,
        UserRole.ENGINEER,
    }:
        return True

    if user.role == UserRole.REPORTER:
        return user.id == reporter_id

    return False


def can_edit_incident(
    user: User,
    *,
    reporter_id: UUID,
    assignee_id: UUID | None,
    status: IncidentStatus,
) -> bool:

    if not user.is_active:
        return False

    if user.role == UserRole.ADMINISTRATOR:
        return True

    if user.role == UserRole.ENGINEER:
        return user.id == assignee_id

    if user.role == UserRole.REPORTER:
        return user.id == reporter_id and status == IncidentStatus.OPEN

    return False


def can_change_incident_status(
    user: User,
    *,
    assignee_id: UUID | None,
) -> bool:

    if not user.is_active:
        return False

    if user.role == UserRole.ADMINISTRATOR:
        return True

    return user.role == UserRole.ENGINEER and user.id == assignee_id


def can_assign_incident(
    user: User,
) -> bool:

    return user.is_active and user.role == UserRole.ADMINISTRATOR


def can_delete_incident(
    user: User,
) -> bool:

    return user.is_active and user.role == UserRole.ADMINISTRATOR

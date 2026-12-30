from incident_platform.core.enums import (
    IncidentStatus,
    UserRole,
)
from incident_platform.core.exceptions import (
    ConflictError,
    ForbiddenError,
)

ALLOWED_TRANSITIONS = {
    IncidentStatus.OPEN: {
        IncidentStatus.ACKNOWLEDGED,
    },
    IncidentStatus.ACKNOWLEDGED: {
        IncidentStatus.IN_PROGRESS,
    },
    IncidentStatus.IN_PROGRESS: {
        IncidentStatus.RESOLVED,
    },
    IncidentStatus.RESOLVED: {
        IncidentStatus.CLOSED,
        IncidentStatus.IN_PROGRESS,
    },
    IncidentStatus.CLOSED: {
        IncidentStatus.OPEN,
    },
}


ADMIN_ONLY_TRANSITIONS = {
    (
        IncidentStatus.RESOLVED,
        IncidentStatus.CLOSED,
    ),
    (
        IncidentStatus.RESOLVED,
        IncidentStatus.IN_PROGRESS,
    ),
    (
        IncidentStatus.CLOSED,
        IncidentStatus.OPEN,
    ),
}


def validate_status_transition(
    current_status: IncidentStatus,
    new_status: IncidentStatus,
    role: UserRole,
) -> None:

    allowed = ALLOWED_TRANSITIONS.get(
        current_status,
        set(),
    )

    if new_status not in allowed:
        raise ConflictError(f"Invalid transition from {current_status.value} to {new_status.value}")

    if (current_status, new_status) in ADMIN_ONLY_TRANSITIONS and role != UserRole.ADMINISTRATOR:
        raise ForbiddenError("Administrator permissions required for this status transition")

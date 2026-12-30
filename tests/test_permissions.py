from uuid import uuid4

import pytest

from incident_platform.core.enums import (
    IncidentStatus,
    UserRole,
)
from incident_platform.core.permissions import (
    can_assign_incident,
    can_change_incident_status,
    can_delete_incident,
    can_edit_incident,
    can_view_incident,
)
from incident_platform.models import User

ACTOR_ID = uuid4()
OTHER_USER_ID = uuid4()


def make_user(
    role: UserRole,
    active: bool = True,
) -> User:

    return User(
        id=ACTOR_ID,
        role=role,
        is_active=active,
    )


@pytest.mark.parametrize(
    "role,owner,active,expected",
    [
        (UserRole.ADMINISTRATOR, False, True, True),
        (UserRole.ENGINEER, False, True, True),
        (UserRole.REPORTER, True, True, True),
        (UserRole.REPORTER, False, True, False),
        (UserRole.ADMINISTRATOR, False, False, False),
    ],
)
def test_incident_view_permissions(
    role,
    owner,
    active,
    expected,
):

    user = make_user(role, active)

    reporter_id = ACTOR_ID if owner else OTHER_USER_ID

    assert (
        can_view_incident(
            user,
            reporter_id=reporter_id,
        )
        is expected
    )


@pytest.mark.parametrize(
    "role,owner,assigned,incident_status,active,expected",
    [
        (
            UserRole.ADMINISTRATOR,
            False,
            False,
            IncidentStatus.OPEN,
            True,
            True,
        ),
        (
            UserRole.ENGINEER,
            False,
            True,
            IncidentStatus.IN_PROGRESS,
            True,
            True,
        ),
        (
            UserRole.ENGINEER,
            False,
            False,
            IncidentStatus.OPEN,
            True,
            False,
        ),
        (
            UserRole.REPORTER,
            True,
            False,
            IncidentStatus.OPEN,
            True,
            True,
        ),
        (
            UserRole.REPORTER,
            True,
            False,
            IncidentStatus.RESOLVED,
            True,
            False,
        ),
        (
            UserRole.REPORTER,
            False,
            False,
            IncidentStatus.OPEN,
            True,
            False,
        ),
        (
            UserRole.ADMINISTRATOR,
            True,
            True,
            IncidentStatus.OPEN,
            False,
            False,
        ),
    ],
)
def test_incident_edit_permissions(
    role,
    owner,
    assigned,
    incident_status,
    active,
    expected,
):

    user = make_user(role, active)

    assert (
        can_edit_incident(
            user,
            reporter_id=(ACTOR_ID if owner else OTHER_USER_ID),
            assignee_id=(ACTOR_ID if assigned else None),
            status=incident_status,
        )
        is expected
    )


@pytest.mark.parametrize(
    "role,assigned,expected",
    [
        (UserRole.ADMINISTRATOR, False, True),
        (UserRole.ENGINEER, True, True),
        (UserRole.ENGINEER, False, False),
        (UserRole.REPORTER, True, False),
    ],
)
def test_incident_status_permissions(
    role,
    assigned,
    expected,
):

    user = make_user(role)

    assert (
        can_change_incident_status(
            user,
            assignee_id=(ACTOR_ID if assigned else None),
        )
        is expected
    )


@pytest.mark.parametrize(
    "role,active,expected",
    [
        (UserRole.ADMINISTRATOR, True, True),
        (UserRole.ENGINEER, True, False),
        (UserRole.REPORTER, True, False),
        (UserRole.ADMINISTRATOR, False, False),
    ],
)
def test_administrative_incident_permissions(
    role,
    active,
    expected,
):

    user = make_user(role, active)

    assert can_assign_incident(user) is expected

    assert can_delete_incident(user) is expected

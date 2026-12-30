from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Uuid,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from incident_platform.core.enums import IncidentStatus
from incident_platform.db.base import Base
from incident_platform.models.mixins import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
)
from incident_platform.models.types import database_enum

if TYPE_CHECKING:
    from incident_platform.models.incident import Incident
    from incident_platform.models.user import User


class StatusHistory(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    __tablename__ = "status_history"

    __table_args__ = (
        CheckConstraint(
            "("
            "old_status IS NULL AND new_status = 'OPEN'"
            ") OR ("
            "old_status IS NOT NULL "
            "AND old_status <> new_status"
            ")",
            name="valid_change",
        ),
        Index(
            "ix_status_history_incident_created_at_id",
            "incident_id",
            "created_at",
            "id",
        ),
    )

    incident_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "incidents.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    changed_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    old_status: Mapped[IncidentStatus | None] = mapped_column(
        database_enum(
            IncidentStatus,
            "old_status",
        ),
        nullable=True,
    )

    new_status: Mapped[IncidentStatus] = mapped_column(
        database_enum(
            IncidentStatus,
            "new_status",
        ),
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    incident: Mapped[Incident] = relationship(
        back_populates="history",
        lazy="raise",
    )

    actor: Mapped[User] = relationship(
        back_populates="status_changes",
        lazy="raise",
    )

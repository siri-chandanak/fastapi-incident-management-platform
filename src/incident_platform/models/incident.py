from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from incident_platform.core.enums import (
    IncidentSeverity,
    IncidentStatus,
)
from incident_platform.db.base import Base
from incident_platform.models.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from incident_platform.models.types import database_enum

if TYPE_CHECKING:
    from incident_platform.models.attachment import Attachment
    from incident_platform.models.comment import Comment
    from incident_platform.models.status_history import StatusHistory
    from incident_platform.models.user import User


class Incident(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incidents"

    __table_args__ = (
        CheckConstraint(
            "length(btrim(title)) BETWEEN 5 AND 200",
            name="title_length",
        ),
        CheckConstraint(
            "length(btrim(description)) BETWEEN 10 AND 5000",
            name="description_length",
        ),
        Index(
            "ix_incidents_created_at_id",
            "created_at",
            "id",
        ),
        Index(
            "ix_incidents_status_created_at_id",
            "status",
            "created_at",
            "id",
        ),
        Index(
            "ix_incidents_severity_created_at_id",
            "severity",
            "created_at",
            "id",
        ),
        Index(
            "ix_incidents_assignee_created_at_id",
            "assignee_id",
            "created_at",
            "id",
        ),
        Index(
            "ix_incidents_reporter_created_at_id",
            "reporter_id",
            "created_at",
            "id",
        ),
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    severity: Mapped[IncidentSeverity] = mapped_column(
        database_enum(
            IncidentSeverity,
            "severity",
        ),
        nullable=False,
    )

    status: Mapped[IncidentStatus] = mapped_column(
        database_enum(
            IncidentStatus,
            "status",
        ),
        nullable=False,
        default=IncidentStatus.OPEN,
        server_default=IncidentStatus.OPEN.value,
    )

    reporter_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    assignee_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    reporter: Mapped[User] = relationship(
        back_populates="reported_incidents",
        foreign_keys=[reporter_id],
        lazy="raise",
    )

    assignee: Mapped[User | None] = relationship(
        back_populates="assigned_incidents",
        foreign_keys=[assignee_id],
        lazy="raise",
    )

    comments: Mapped[list[Comment]] = relationship(
        back_populates="incident",
        lazy="raise",
        passive_deletes="all",
    )

    attachments: Mapped[list[Attachment]] = relationship(
        back_populates="incident",
        lazy="raise",
        passive_deletes="all",
    )

    history: Mapped[list[StatusHistory]] = relationship(
        back_populates="incident",
        lazy="raise",
        passive_deletes="all",
    )

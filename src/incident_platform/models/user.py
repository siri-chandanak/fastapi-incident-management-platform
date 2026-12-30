from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Integer,
    String,
    true,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from incident_platform.core.enums import UserRole
from incident_platform.db.base import Base
from incident_platform.models.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)
from incident_platform.models.types import database_enum

if TYPE_CHECKING:
    from incident_platform.models.attachment import Attachment
    from incident_platform.models.comment import Comment
    from incident_platform.models.incident import Incident
    from incident_platform.models.password_reset_token import (
        PasswordResetToken,
    )
    from incident_platform.models.status_history import StatusHistory


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "length(btrim(name)) BETWEEN 2 AND 100",
            name="name_length",
        ),
        CheckConstraint(
            "email = lower(btrim(email))",
            name="email_normalized",
        ),
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    email: Mapped[str] = mapped_column(
        String(254),
        nullable=False,
        unique=True,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    role: Mapped[UserRole] = mapped_column(
        database_enum(UserRole, "role"),
        nullable=False,
        default=UserRole.REPORTER,
        server_default=UserRole.REPORTER.value,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )

    reported_incidents: Mapped[list[Incident]] = relationship(
        back_populates="reporter",
        foreign_keys="Incident.reporter_id",
        lazy="raise",
        passive_deletes="all",
    )

    assigned_incidents: Mapped[list[Incident]] = relationship(
        back_populates="assignee",
        foreign_keys="Incident.assignee_id",
        lazy="raise",
        passive_deletes="all",
    )

    comments: Mapped[list[Comment]] = relationship(
        back_populates="author",
        lazy="raise",
        passive_deletes="all",
    )

    attachments: Mapped[list[Attachment]] = relationship(
        back_populates="uploader",
        lazy="raise",
        passive_deletes="all",
    )

    status_changes: Mapped[list[StatusHistory]] = relationship(
        back_populates="actor",
        lazy="raise",
        passive_deletes="all",
    )

    password_reset_tokens: Mapped[list[PasswordResetToken]] = relationship(
        back_populates="user",
        lazy="raise",
        passive_deletes="all",
    )

    auth_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

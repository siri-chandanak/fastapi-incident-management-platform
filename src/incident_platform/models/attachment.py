from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from incident_platform.db.base import Base
from incident_platform.models.mixins import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from incident_platform.models.incident import Incident
    from incident_platform.models.user import User


class Attachment(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    __tablename__ = "attachments"

    __table_args__ = (
        CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 10485760",
            name="valid_size",
        ),
        CheckConstraint(
            "content_type IN ('image/png', 'image/jpeg', 'image/webp')",
            name="allowed_content_type",
        ),
        Index(
            "ix_attachments_incident_created_at_id",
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

    uploaded_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    object_key: Mapped[str] = mapped_column(
        String(1024),
        nullable=False,
        unique=True,
    )

    content_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    incident: Mapped[Incident] = relationship(
        back_populates="attachments",
        lazy="raise",
    )

    uploader: Mapped[User] = relationship(
        back_populates="attachments",
        lazy="raise",
    )

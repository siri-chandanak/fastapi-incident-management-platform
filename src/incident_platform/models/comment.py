from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Text,
    Uuid,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from incident_platform.db.base import Base
from incident_platform.models.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from incident_platform.models.incident import Incident
    from incident_platform.models.user import User


class Comment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "comments"

    __table_args__ = (
        CheckConstraint(
            "length(btrim(content)) BETWEEN 1 AND 5000",
            name="content_length",
        ),
        Index(
            "ix_comments_incident_created_at_id",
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

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "users.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    incident: Mapped[Incident] = relationship(
        back_populates="comments",
        lazy="raise",
    )

    author: Mapped[User] = relationship(
        back_populates="comments",
        lazy="raise",
    )

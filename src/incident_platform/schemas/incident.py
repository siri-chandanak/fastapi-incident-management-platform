from datetime import datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from incident_platform.core.enums import (
    IncidentSeverity,
    IncidentStatus,
)


class IncidentCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    severity: IncidentSeverity


class IncidentUpdate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    title: str | None = Field(
        default=None,
        min_length=5,
        max_length=200,
    )

    description: str | None = Field(
        default=None,
        min_length=10,
        max_length=5000,
    )

    severity: IncidentSeverity | None = None

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        return self


class IncidentResponse(IncidentCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: IncidentStatus

    reporter_id: UUID
    assignee_id: UUID | None = None

    created_at: datetime
    updated_at: datetime


class IncidentAssignmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignee_id: UUID | None


class IncidentStatusUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    status: IncidentStatus
    reason: str = Field(
        min_length=2,
        max_length=1000,
    )


class IncidentFilters(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    severity: IncidentSeverity | None = None
    status: IncidentStatus | None = None

    assignee_id: UUID | None = None
    reporter_id: UUID | None = None

    unassigned: bool | None = None

    created_from: AwareDatetime | None = None
    created_to: AwareDatetime | None = None

    q: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )

    limit: int = Field(
        default=20,
        ge=1,
        le=100,
    )

    offset: int = Field(
        default=0,
        ge=0,
    )

    before_created_at: AwareDatetime | None = None
    before_id: UUID | None = None

    @model_validator(mode="after")
    def validate_filters(self):

        if (
            self.created_from is not None
            and self.created_to is not None
            and self.created_from >= self.created_to
        ):
            raise ValueError("created_from must be earlier than created_to")

        if self.unassigned is True and self.assignee_id is not None:
            raise ValueError("Cannot combine unassigned=true with assignee_id")

        if (self.before_created_at is None) != (self.before_id is None):
            raise ValueError("Both cursor fields are required")

        if self.before_id is not None and self.offset != 0:
            raise ValueError("Cannot combine cursor and offset pagination")

        return self

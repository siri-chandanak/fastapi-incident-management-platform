from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StrictBool,
    StringConstraints,
    field_validator,
)

from incident_platform.core.enums import UserRole


class UserRegister(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=2,
            max_length=100,
        ),
    ]

    email: EmailStr

    password: SecretStr = Field(
        min_length=15,
        max_length=128,
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:

        normalized = value.strip().lower()

        if len(normalized) > 254:
            raise ValueError("Email must not exceed 254 characters")

        return normalized


class UserResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserRoleUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    role: UserRole


class UserActiveUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    is_active: StrictBool

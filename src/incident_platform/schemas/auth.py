from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    email: EmailStr

    password: SecretStr = Field(
        min_length=1,
        max_length=128,
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:

        normalized = value.strip().lower()

        if len(normalized) > 254:
            raise ValueError("Email must not exceed 254 characters")

        return normalized


class TokenResponse(BaseModel):
    access_token: str

    token_type: Literal["bearer"] = "bearer"

    expires_in: int

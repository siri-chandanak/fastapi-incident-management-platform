from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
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


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()

        if len(normalized) > 254:
            raise ValueError("Email is too long")

        return normalized


class PasswordResetConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: SecretStr = Field(
        min_length=43,
        max_length=43,
    )

    new_password: SecretStr = Field(
        min_length=15,
        max_length=128,
    )

    confirm_password: SecretStr = Field(
        min_length=15,
        max_length=128,
    )

    @model_validator(mode="after")
    def passwords_match(self) -> "PasswordResetConfirm":
        if self.new_password.get_secret_value() != self.confirm_password.get_secret_value():
            raise ValueError("Passwords do not match")

        return self


class PasswordResetResponse(BaseModel):
    message: str

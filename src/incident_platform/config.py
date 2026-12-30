from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import EmailStr, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    # Application configuration
    app_name: str = "Incident Management Platform"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False

    # PostgreSQL configuration
    db_host: str = "127.0.0.1"

    db_port: int = Field(
        default=5433,
        ge=1,
        le=65535,
    )

    db_name: str = "incident_db"
    db_user: str = "incident_user"
    db_password: SecretStr

    # Connection pool configuration
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)
    db_pool_timeout: int = Field(default=10, ge=1)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="INCIDENT_",
        extra="ignore",
    )

    @property
    def database_url(self) -> URL:

        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


class JWTSettings(BaseSettings):
    jwt_secret: SecretStr = Field(
        min_length=32,
    )

    jwt_issuer: str = Field(
        default="incident-platform",
        min_length=1,
    )

    jwt_audience: str = Field(
        default="incident-platform-api",
        min_length=1,
    )

    jwt_access_token_minutes: int = Field(
        default=15,
        ge=1,
        le=60,
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="INCIDENT_",
        extra="ignore",
    )


class EmailSettings(BaseSettings):
    smtp_host: str = "127.0.0.1"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_from: EmailStr = "no-reply@example.com"
    smtp_timeout_seconds: float = Field(default=10, gt=0)

    password_reset_token_minutes: int = Field(
        default=15,
        ge=5,
        le=60,
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="INCIDENT_",
        extra="ignore",
    )


class RedisSettings(BaseSettings):
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:6379/0")

    redis_max_connections: int = Field(
        default=32,
        ge=1,
        le=200,
    )

    redis_timeout_seconds: float = Field(
        default=2.0,
        gt=0,
        le=10,
    )

    rate_limit_namespace: str = "incident-platform:rl:v1"

    rate_limit_key_secret: SecretStr = Field(min_length=32)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="INCIDENT_",
        extra="ignore",
    )


class AttachmentSettings(BaseSettings):
    attachment_backend: Literal["local", "s3"] = "local"

    attachment_directory: Path = Path("var/attachments")

    s3_bucket: str = "incident-attachments"
    s3_region: str = "us-east-1"
    s3_endpoint_url: str | None = None

    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="INCIDENT_",
        extra="ignore",
    )


@lru_cache
def get_attachment_settings() -> AttachmentSettings:
    return AttachmentSettings()


@lru_cache
def get_redis_settings() -> RedisSettings:
    return RedisSettings()


@lru_cache
def get_email_settings() -> EmailSettings:
    return EmailSettings()


@lru_cache
def get_settings() -> Settings:

    return Settings()


@lru_cache
def get_jwt_settings() -> JWTSettings:

    return JWTSettings()

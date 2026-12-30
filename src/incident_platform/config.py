from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    # Application settings
    app_name: str = "Incident Management Platform"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False

    # Database settings
    db_host: str = "127.0.0.1"
    db_port: int = Field(default=5433, ge=1, le=65535)

    db_name: str = "incident_db"
    db_user: str = "incident_user"
    db_password: SecretStr

    # Connection pooling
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


@lru_cache
def get_settings() -> Settings:
    return Settings()

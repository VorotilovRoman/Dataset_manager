"""Application configuration. Only the selected storage mode is required."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Image Dataset Manager"
    app_log_level: str = "INFO"
    app_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    storage_mode: Literal["sql", "s3"] = "sql"
    database_url: str | None = "sqlite:///./data/idm.sqlite3"
    auto_migrate: bool = True
    # Only managed local profiles may be started. Remote endpoints never invoke Docker.
    local_docker_autostart: bool = True
    local_docker_autocreate: bool = False
    startup_wait_seconds: int = Field(default=30, ge=1, le=180)
    s3_endpoint_url: str | None = None
    s3_bucket: str = "image-dataset-manager"
    s3_region: str = "us-east-1"
    s3_access_key: SecretStr | None = None
    s3_secret_key: SecretStr | None = None
    s3_prefix: str = "idm/v1"
    api_token: SecretStr = Field(..., min_length=12)

    @model_validator(mode="after")
    def validate_selected_backend(self) -> "Settings":
        if self.storage_mode == "sql" and not self.database_url:
            raise ValueError("DATABASE_URL is required in sql mode")
        if self.storage_mode == "s3" and not (
            self.s3_access_key and self.s3_secret_key
        ):
            raise ValueError("S3_ACCESS_KEY and S3_SECRET_KEY are required in s3 mode")
        if not self.s3_prefix or any(part in {"", ".", ".."} for part in self.s3_prefix.strip("/").split("/")):
            raise ValueError("S3_PREFIX must be a non-empty safe object prefix")
        return self

    @property
    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.app_cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

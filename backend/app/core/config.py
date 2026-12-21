"""Application configuration. Only the selected storage mode is required."""
from functools import lru_cache
import os
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def resolve_state_root() -> Path:
    """Use a stable state directory only when explicitly selected."""
    value = os.environ.get("IDM_STATE_ROOT")
    if value is None:
        return PROJECT_ROOT
    path = Path(value)
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("IDM_STATE_ROOT must name an existing absolute directory")
    return path.resolve()


STATE_ROOT = resolve_state_root()


def validated_ca_file(value: str | None) -> str | None:
    if value is None:
        return None
    path = Path(value)
    if (not path.is_absolute() or not path.is_file() or path.resolve(strict=True) != path
            or not 0 < path.stat().st_size <= 16 * 1024 * 1024):
        raise ValueError("Invalid explicit CA file")
    return str(path)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=STATE_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings,
                                   dotenv_settings, file_secret_settings):
        if STATE_ROOT != PROJECT_ROOT:
            # Installed storage identity must not be redirected by inherited developer variables.
            return init_settings, dotenv_settings, file_secret_settings
        return init_settings, env_settings, dotenv_settings, file_secret_settings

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
    s3_allow_initialize: bool = True
    s3_endpoint_url: str | None = None
    s3_ca_bundle: str | None = None
    s3_bucket: str = "image-dataset-manager"
    s3_region: str = "us-east-1"
    s3_access_key: SecretStr | None = None
    s3_secret_key: SecretStr | None = None
    s3_prefix: str = "idm/v1"
    # Stage 3 image-upload limits (new APIs will use these values).
    max_upload_bytes: int = Field(default=128 * 1024 * 1024, ge=1, le=512 * 1024 * 1024)
    max_batch_bytes: int = Field(default=512 * 1024 * 1024, ge=1, le=2 * 1024 * 1024 * 1024)
    max_batch_files: int = Field(default=20, ge=1, le=100)
    # Permitted encoded multipart headers/boundaries on top of actual image bytes.
    max_http_multipart_overhead_bytes: int = Field(default=1024 * 1024, ge=1024, le=8 * 1024 * 1024)
    max_annotation_json_bytes: int = Field(default=4 * 1024 * 1024, ge=1024, le=16 * 1024 * 1024)
    max_image_pixels: int = Field(default=80_000_000, ge=1, le=200_000_000)
    max_image_frames: int = Field(default=32, ge=1, le=256)
    thumbnail_max_edge: int = Field(default=320, ge=32, le=2048)
    api_token: SecretStr = Field(..., min_length=12)

    @model_validator(mode="after")
    def validate_selected_backend(self) -> "Settings":
        if self.storage_mode == "sql" and not self.database_url:
            raise ValueError("DATABASE_URL is required in sql mode")
        if self.storage_mode == "s3" and not (
            self.s3_access_key and self.s3_secret_key
        ):
            raise ValueError("S3_ACCESS_KEY and S3_SECRET_KEY are required in s3 mode")
        if self.storage_mode == "s3" and self.s3_ca_bundle is not None:
            from urllib.parse import urlsplit
            if urlsplit(self.s3_endpoint_url or "").scheme != "https":
                raise ValueError("S3 CA bundle requires HTTPS")
            validated_ca_file(self.s3_ca_bundle)
        if not self.s3_prefix or any(part in {"", ".", ".."} for part in self.s3_prefix.strip("/").split("/")):
            raise ValueError("S3_PREFIX must be a non-empty safe object prefix")
        return self

    @property
    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.app_cors_origins.split(",") if item.strip()]


def load_settings(root=STATE_ROOT, base=None) -> Settings:
    from app.storage.cutover import select_settings
    return select_settings(root, base if base is not None else Settings(_env_file=Path(root)/".env"))


@lru_cache
def get_settings() -> Settings:
    return load_settings()

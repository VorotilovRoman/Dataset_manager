"""Only this factory knows which concrete backend to instantiate."""
from app.core.config import Settings
from app.storage.contracts.base import StorageBackend


def make_storage_backend(settings: Settings) -> StorageBackend:
    if settings.storage_mode == "sql":
        from app.storage.sql.backend import SQLBackend
        return SQLBackend(settings)
    if settings.storage_mode == "s3":
        from app.storage.s3.backend import S3Backend
        return S3Backend(settings)
    raise ValueError(f"Unsupported STORAGE_MODE: {settings.storage_mode}")

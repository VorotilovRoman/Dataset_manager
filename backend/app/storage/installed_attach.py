"""Read-only validation before attaching an already initialized provider."""
from app.core.config import Settings


def check_postgres(settings: Settings) -> None:
    import psycopg
    from sqlalchemy.engine import make_url

    url = make_url(settings.database_url)
    # No DDL, no test writes, no migration. Query the exact current revision.
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(dsn, connect_timeout=5,
                         options="-c default_transaction_read_only=on -c statement_timeout=10000") as conn:
        with conn.cursor() as cursor:
            cursor.execute("SHOW server_version_num")
            version = int(cursor.fetchone()[0])
            if not 170000 <= version < 180000:
                raise RuntimeError("PostgreSQL 17 is required")
            cursor.execute("SELECT version_num FROM schema_migrations")
            if cursor.fetchall() != [("0010_history_compat",)]:
                raise RuntimeError("Storage schema is not the supported revision")


def check_s3(settings: Settings) -> None:
    from app.storage.s3.backend import S3Backend
    from app.storage.s3.dataset_layout import select_layout
    from botocore.config import Config
    import boto3

    client = boto3.client(
        "s3", endpoint_url=settings.s3_endpoint_url, region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key.get_secret_value(),
        aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                      connect_timeout=5, read_timeout=10, retries={"total_max_attempts": 1}),
    )
    backend = S3Backend(settings, client=client)
    try:
        backend.check_ready()
        select_layout(backend)
    finally:
        backend.close()


def check_existing(settings: Settings) -> None:
    if settings.auto_migrate or settings.s3_allow_initialize:
        raise RuntimeError("Existing-storage attachment must disable automatic initialization")
    if settings.storage_mode == "sql" and (settings.database_url or "").startswith("postgresql+psycopg://"):
        check_postgres(settings)
    elif settings.storage_mode == "s3":
        check_s3(settings)
    else:
        raise RuntimeError("Unsupported existing storage attachment")

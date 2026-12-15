"""Read-only validation before attaching an already initialized provider."""
from urllib.parse import urlsplit

from app.core.config import Settings

LOCAL = {"localhost", "127.0.0.1", "::1"}


def check_postgres(settings: Settings) -> None:
    import psycopg
    from sqlalchemy.engine import make_url

    url = make_url(settings.database_url)
    # No DDL, no test writes, no migration. Query the exact current revision.
    if (url.drivername != "postgresql+psycopg" or not url.host or not url.port
            or not url.database or not url.username or not url.password
            or set(url.query) != {"sslmode", "connect_timeout"}
            or url.query["connect_timeout"] != "5"
            or url.query["sslmode"] not in {"verify-full", "disable"}
            or (url.query["sslmode"] == "disable" and url.host.lower() not in LOCAL)):
        raise RuntimeError("Unsafe PostgreSQL connection settings")
    with psycopg.connect(host=url.host, port=url.port, dbname=url.database,
                         user=url.username, password=url.password, sslmode=url.query["sslmode"],
                         connect_timeout=5,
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

    endpoint = urlsplit(settings.s3_endpoint_url or "")
    if (endpoint.scheme not in {"http", "https"} or not endpoint.hostname
            or endpoint.username is not None or endpoint.password is not None
            or endpoint.path not in {"", "/"} or endpoint.query or endpoint.fragment
            or (endpoint.scheme == "http" and endpoint.hostname.lower() not in LOCAL)):
        raise RuntimeError("Unsafe S3 endpoint")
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

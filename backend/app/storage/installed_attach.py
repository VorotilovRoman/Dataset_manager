"""Read-only validation before attaching an already initialized provider."""
from urllib.parse import urlsplit

from app.core.config import Settings, validated_ca_file

LOCAL = {"localhost", "127.0.0.1", "::1"}


class AttachError(RuntimeError):
    """Stable safe diagnostic; never include DSN, credentials or server output."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def classify_failure(mode: str, exc: Exception) -> str:
    if isinstance(exc, AttachError):
        return exc.code
    if mode == "postgres":
        state = getattr(exc, "sqlstate", None)
        if state in {"28P01", "28000"}:
            return "PG_AUTH_REJECTED"
        if state == "3D000":
            return "PG_DATABASE_MISSING"
        if state == "42501":
            return "PG_PERMISSION_DENIED"
        if state in {"42P01", "3F000"}:
            return "PG_SCHEMA_INCOMPATIBLE"
        if state == "57014":
            return "PG_QUERY_TIMEOUT"
        # libpq connection errors do not reliably carry a SQLSTATE.
        return "PG_CONNECTION_OR_TLS_FAILED"
    if mode == "s3":
        from botocore.exceptions import (ClientError, ConnectTimeoutError, ReadTimeoutError,
                                         EndpointConnectionError, SSLError)

        if isinstance(exc, SSLError):
            return "S3_TLS_FAILED"
        if isinstance(exc, (ConnectTimeoutError, ReadTimeoutError)):
            return "S3_TIMEOUT"
        if isinstance(exc, EndpointConnectionError):
            return "S3_CONNECTION_FAILED"
        if isinstance(exc, ClientError):
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"InvalidAccessKeyId", "SignatureDoesNotMatch", "InvalidToken", "ExpiredToken"}:
                return "S3_AUTH_REJECTED"
            if code in {"AccessDenied", "Forbidden", "403"}:
                return "S3_PERMISSION_OR_AUTH_REJECTED"
            if code in {"NoSuchBucket", "NoSuchKey", "NotFound", "404"}:
                return "S3_BUCKET_OR_SCHEMA_MISSING"
            return "S3_REQUEST_FAILED"
        if isinstance(exc, RuntimeError):
            return "S3_SCHEMA_OR_RESTORE_PENDING"
        return "S3_CONNECTION_OR_SCHEMA_FAILED"
    return "UNSUPPORTED_STORAGE"



def check_postgres(settings: Settings) -> None:
    import psycopg
    from sqlalchemy.engine import make_url

    url = make_url(settings.database_url)
    # No DDL, no test writes, no migration. Query the exact current revision.
    if (url.drivername != "postgresql+psycopg" or not url.host or not url.port
            or not url.database or not url.username or not url.password
            or not {"sslmode", "connect_timeout"} <= set(url.query) <= {"sslmode", "connect_timeout", "sslrootcert"}
            or url.query["connect_timeout"] != "5"
            or url.query["sslmode"] not in {"verify-full", "disable"}
            or (url.query["sslmode"] == "disable" and url.host.lower() not in LOCAL)):
        raise AttachError("PG_UNSAFE_PROFILE")
    trust = {}
    if "sslrootcert" in url.query:
        try:
            if url.query["sslmode"] != "verify-full" or not isinstance(url.query["sslrootcert"], str):
                raise ValueError("TLS required")
            trust["sslrootcert"] = validated_ca_file(url.query["sslrootcert"])
        except (OSError, ValueError):
            raise AttachError("PG_UNSAFE_CA_FILE") from None
    with psycopg.connect(host=url.host, port=url.port, dbname=url.database,
                         user=url.username, password=url.password, sslmode=url.query["sslmode"],
                         connect_timeout=5, **trust,
                         options="-c default_transaction_read_only=on -c statement_timeout=10000") as conn:
        with conn.cursor() as cursor:
            cursor.execute("SHOW server_version_num")
            version = int(cursor.fetchone()[0])
            if not 170000 <= version < 180000:
                raise AttachError("PG_VERSION_INCOMPATIBLE")
            cursor.execute("SELECT version_num FROM schema_migrations")
            if cursor.fetchall() != [("0010_history_compat",)]:
                raise AttachError("PG_SCHEMA_INCOMPATIBLE")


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
        raise AttachError("S3_UNSAFE_PROFILE")
    trust = {"verify": True}
    if settings.s3_ca_bundle is not None:
        try:
            if endpoint.scheme != "https":
                raise ValueError("TLS required")
            trust["verify"] = validated_ca_file(settings.s3_ca_bundle)
        except (OSError, ValueError):
            raise AttachError("S3_UNSAFE_CA_FILE") from None
    client = boto3.client(
        "s3", endpoint_url=settings.s3_endpoint_url, region_name=settings.s3_region, **trust,
        aws_access_key_id=settings.s3_access_key.get_secret_value(),
        aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, proxies={},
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
        raise AttachError("INITIALIZATION_NOT_ALLOWED")
    if settings.storage_mode == "sql" and (settings.database_url or "").startswith("postgresql+psycopg://"):
        mode, check = "postgres", check_postgres
    elif settings.storage_mode == "s3":
        mode, check = "s3", check_s3
    else:
        raise AttachError("UNSUPPORTED_STORAGE")
    try:
        check(settings)
    except Exception as exc:
        raise AttachError(classify_failure(mode, exc)) from None

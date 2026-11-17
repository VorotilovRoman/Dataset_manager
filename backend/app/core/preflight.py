"""Safe preflight for locally launched backends.

Only an exact match to a private local storage profile permits Docker management.
No Docker calls occur for SQLite, remote endpoints, or unmatched profiles.
The ASGI app itself has no Docker dependency (including Docker Compose deployments).
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from app.core.config import PROJECT_ROOT, Settings


class PreflightError(RuntimeError):
    """A user-actionable startup failure (must not contain credentials)."""


class ServiceUnavailable(Exception):
    """The selected endpoint is not yet accepting requests."""


@dataclass(frozen=True)
class LocalService:
    mode: str
    container: str
    image: str
    volume: str
    port: int
    user: str = ""
    password: str = ""
    database: str = ""
    console_port: int = 0


def _is_loopback(host: str | None) -> bool:
    return (host or "").lower() in {"127.0.0.1", "localhost", "::1"}


def _kind(settings: Settings) -> str:
    if settings.storage_mode == "s3":
        return "s3"
    if settings.database_url and settings.database_url.startswith("sqlite:"):
        return "sqlite"
    if settings.database_url and settings.database_url.startswith("postgresql"):
        return "postgres"
    raise PreflightError("Unsupported database driver. Use SQLite, PostgreSQL or S3.")


def find_local_service(settings: Settings, root: Path = PROJECT_ROOT) -> LocalService | None:
    """Find a *verified* local profile. Never infer Docker ownership from a port alone."""
    mode = _kind(settings)
    if mode == "sqlite":
        return None
    path = root / "config" / "storage-profiles.local.json"
    if not path.is_file():
        return None
    try:
        profiles = json.loads(path.read_text(encoding="utf-8-sig"))
        raw = profiles[mode]
        if mode == "postgres":
            url = urlsplit(settings.database_url or "")
            if not _is_loopback(url.hostname) or raw["database_url"] != settings.database_url:
                return None
            port = url.port
            if port is None:
                return None
            from urllib.parse import unquote
            service = LocalService(mode, raw["container"], raw["image"], raw["volume"],
                                   port, unquote(url.username or ""), unquote(url.password or ""),
                                   unquote(url.path.lstrip("/")))
        else:
            endpoint = urlsplit(settings.s3_endpoint_url or "")
            if not _is_loopback(endpoint.hostname) or not endpoint.port:
                return None
            if not all((raw.get("endpoint_url") == settings.s3_endpoint_url,
                        raw.get("bucket") == settings.s3_bucket,
                        raw.get("access_key") == (settings.s3_access_key.get_secret_value() if settings.s3_access_key else None),
                        raw.get("secret_key") == (settings.s3_secret_key.get_secret_value() if settings.s3_secret_key else None),
                        raw.get("region", "us-east-1") == settings.s3_region,
                        raw.get("prefix", "idm/v1") == settings.s3_prefix)):
                return None
            service = LocalService(mode, raw["container"], raw["image"], raw["volume"],
                                   endpoint.port, raw["access_key"], raw["secret_key"],
                                   console_port=int(raw.get("console_port", 9001)))
        if not all((service.container, service.image, service.volume, service.port)):
            return None
        return service
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def _docker(*args: str, env: dict[str, str] | None = None, timeout: int = 20) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(["docker", *args], capture_output=True, text=True,
                              timeout=timeout, check=False, env=env)
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        raise PreflightError("Docker CLI is unavailable or timed out. Start Docker Desktop and check 'docker info'.") from exc


def _ensure_docker_engine() -> None:
    if not shutil.which("docker"):
        raise PreflightError("Docker is not installed. Install/start Docker Desktop or disable LOCAL_DOCKER_AUTOSTART.")
    result = _docker("info", "--format", "{{.ServerVersion}}")
    if result.returncode:
        raise PreflightError("Docker Engine is not running. Start Docker Desktop, wait for Engine running, then retry. Check: docker info")


def _expected_ports(service: LocalService) -> dict[str, tuple[str, str]]:
    if service.mode == "postgres":
        return {"5432/tcp": ("127.0.0.1", str(service.port))}
    return {"9000/tcp": ("127.0.0.1", str(service.port)),
            "9001/tcp": ("127.0.0.1", str(service.console_port))}


def _verify_container(service: LocalService, info: dict[str, Any]) -> None:
    """Reject other containers, including same-name containers with unexpected mounts."""
    config = info.get("Config") or {}
    if (info.get("Name") or "").lstrip("/") != service.container or config.get("Image") != service.image:
        raise PreflightError(f"Container {service.container} does not match the configured image/name; refusing to manage it.")
    mounts = info.get("Mounts") or []
    expected_mount = "/var/lib/postgresql/data" if service.mode == "postgres" else "/data"
    if not any(m.get("Type") == "volume" and m.get("Name") == service.volume and
               m.get("Destination") == expected_mount for m in mounts):
        raise PreflightError(f"Container {service.container} uses a different data volume; refusing to manage it.")
    ports = (info.get("HostConfig") or {}).get("PortBindings") or {}
    for container_port, (host, port) in _expected_ports(service).items():
        if not any(p.get("HostIp") == host and str(p.get("HostPort")) == port for p in ports.get(container_port) or []):
            raise PreflightError(f"Container {service.container} uses different port bindings; refusing to manage it.")
    values = dict(pair.split("=", 1) for pair in config.get("Env") or [] if "=" in pair)
    expected = ({"POSTGRES_USER": service.user, "POSTGRES_PASSWORD": service.password,
                 "POSTGRES_DB": service.database} if service.mode == "postgres"
                else {"MINIO_ROOT_USER": service.user, "MINIO_ROOT_PASSWORD": service.password})
    if any(values.get(k) != v for k, v in expected.items()):
        raise PreflightError(f"Container {service.container} has different local credentials; refusing to manage it.")


def _create_container(service: LocalService) -> None:
    env = os.environ.copy()
    if service.mode == "postgres":
        env.update(POSTGRES_USER=service.user, POSTGRES_PASSWORD=service.password,
                   POSTGRES_DB=service.database)
        args = ["run", "-d", "--name", service.container,
                "--label", "io.image-dataset-manager.managed=true",
                "-p", f"127.0.0.1:{service.port}:5432",
                "-e", "POSTGRES_USER", "-e", "POSTGRES_PASSWORD", "-e", "POSTGRES_DB",
                "-v", f"{service.volume}:/var/lib/postgresql/data", service.image]
    else:
        env.update(MINIO_ROOT_USER=service.user, MINIO_ROOT_PASSWORD=service.password)
        args = ["run", "-d", "--name", service.container,
                "--label", "io.image-dataset-manager.managed=true",
                "-p", f"127.0.0.1:{service.port}:9000",
                "-p", f"127.0.0.1:{service.console_port}:9001",
                "-e", "MINIO_ROOT_USER", "-e", "MINIO_ROOT_PASSWORD",
                "-v", f"{service.volume}:/data", service.image,
                "server", "/data", "--console-address", ":9001"]
    result = _docker(*args, env=env, timeout=300)
    if result.returncode:
        raise PreflightError(f"Could not create {service.container}. Check Docker ports/volumes and 'docker ps -a'.")


def _start_local_service(service: LocalService, allow_create: bool) -> None:
    _ensure_docker_engine()
    inspected = _docker("inspect", service.container)
    if inspected.returncode:
        message = (inspected.stderr or "").lower()
        if "no such object" not in message and "no such container" not in message:
            raise PreflightError(f"Unable to inspect {service.container}. Check Docker permissions.")
        if not allow_create:
            raise PreflightError(
                f"Local container {service.container} is missing. Run scripts\\switch_{'postgres' if service.mode == 'postgres' else 's3'}.cmd "
                "to create it, or enable LOCAL_DOCKER_AUTOCREATE=true."
            )
        _create_container(service)
        return
    try:
        payload = json.loads(inspected.stdout)
        info = payload[0] if isinstance(payload, list) else payload
        _verify_container(service, info)
    except (ValueError, TypeError, IndexError) as exc:
        raise PreflightError(f"Invalid Docker inspect response for {service.container}.") from exc
    status = (info.get("State") or {}).get("Status")
    if status != "running":
        result = _docker("start", service.container)
        if result.returncode:
            raise PreflightError(f"Failed to start {service.container}. Check 'docker logs {service.container}'.")


def _tcp_available(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.6):
            return True
    except OSError:
        return False


def _probe_service(settings: Settings) -> None:
    mode = _kind(settings)
    if mode == "sqlite":
        return
    if mode == "postgres":
        url = settings.database_url or ""
        parsed = urlsplit(url)
        try:
            import psycopg
            with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1),
                                 connect_timeout=2) as connection:
                connection.execute("SELECT 1")
        except Exception as exc:
            if parsed.hostname and parsed.port and _tcp_available(parsed.hostname, parsed.port):
                raise PreflightError("PostgreSQL is reachable but authentication/database check failed. Verify DATABASE_URL and database permissions.") from exc
            raise ServiceUnavailable("PostgreSQL is not accepting connections.") from exc
        return
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError
    import boto3
    client = boto3.client(
        "s3", endpoint_url=settings.s3_endpoint_url,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key.get_secret_value() if settings.s3_access_key else None,
        aws_secret_access_key=settings.s3_secret_key.get_secret_value() if settings.s3_secret_key else None,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                      connect_timeout=1, read_timeout=2, retries={"max_attempts": 1}),
    )
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchBucket", "NotFound"}:
            return  # storage adapter creates a missing bucket after startup
        raise PreflightError(f"S3 endpoint responded with {code or 'an error'}. Check credentials/bucket permissions; Docker will not be modified.") from exc
    except (BotoCoreError, OSError) as exc:
        parsed = urlsplit(settings.s3_endpoint_url or "")
        if parsed.hostname and parsed.port and _tcp_available(parsed.hostname, parsed.port):
            raise PreflightError("S3 endpoint is reachable but S3 API failed. Check service URL and credentials.") from exc
        raise ServiceUnavailable("S3 API is not accepting connections.") from exc
    finally:
        client.close()


def run_preflight(settings: Settings, *, root: Path = PROJECT_ROOT,
                  allow_docker: bool | None = None, allow_create: bool | None = None) -> str:
    """Ensure selected storage is ready before starting Uvicorn.

    Docker is only consulted for a local, explicitly matching private profile.
    """
    mode = _kind(settings)
    if mode == "sqlite":
        return "SQLite selected; no Docker required."
    docker_enabled = settings.local_docker_autostart if allow_docker is None else allow_docker
    create_enabled = settings.local_docker_autocreate if allow_create is None else allow_create
    service = find_local_service(settings, root) if docker_enabled else None
    try:
        _probe_service(settings)
        return f"{mode.upper()} endpoint is ready."
    except PreflightError:
        raise
    except ServiceUnavailable:
        pass

    if service is not None:
        # Never change Docker if something else is already listening at the port.
        address = urlsplit(settings.database_url or "") if mode == "postgres" else urlsplit(settings.s3_endpoint_url or "")
        if address.hostname and address.port and _tcp_available(address.hostname, address.port):
            raise PreflightError(f"Port {address.port} is in use but the {mode.upper()} service is not ready. Refusing to change Docker containers.")
        _start_local_service(service, create_enabled)
        hint = f"Check 'docker logs {service.container}'."
    else:
        hint = ("Configured endpoint is remote or does not match a private local Docker profile. "
                "No containers were touched. Check that the server is running and the endpoint is correct.")

    deadline = time.monotonic() + settings.startup_wait_seconds
    while True:
        try:
            _probe_service(settings)
            return f"{mode.upper()} endpoint is ready."
        except PreflightError:
            raise
        except ServiceUnavailable:
            if time.monotonic() >= deadline:
                raise PreflightError(f"{mode.upper()} did not become ready within {settings.startup_wait_seconds}s. {hint}") from None
            time.sleep(1)

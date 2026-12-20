"""Disposable installed ZIP acceptance against PostgreSQL 17 and SILO.

Only creates fresh localhost Docker containers with random names, anonymous
volumes and generated credentials. Never attaches to an existing provider.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time

from install_windows import archive_identity, create_state, install, clean_environment
from installed_permissions import protect_state, safe_acl_failure
from installed_profiles import load_profile
import managed_provider as managed
from installed_sqlite_backup import atomic_json
from test_windows_distribution import check_http, manager, remove, state_of
from run_stage3_minio_acceptance import IMAGE as SILO_IMAGE

ROOT = Path(__file__).resolve().parents[1]
PG_IMAGE = "postgres:17-alpine@sha256:69bacad2d537e24ac7f3e54cf875c3f0c2e8a985a40db3f63d27ab777748cd67"
STORAGE_LABEL = "idm.cd.installed-provider"
CID = re.compile(r"[a-f0-9]{64}")
PROVIDER_CHECKS = ("initialized", "installed-attach", "catalog-restart", "uninstall-preserves-provider")


def docker_call(docker: list[str], *args: str, env=None, timeout=30) -> str:
    result = subprocess.run([*docker, *args], cwd=ROOT, env=env,
                            capture_output=True, text=True, check=False, timeout=timeout)
    if result.returncode != 0:
        # Never echo docker arguments or stderr: inspect/exec may include secrets.
        raise RuntimeError("Docker command failed: " + args[0])
    return result.stdout.strip()


def local_docker() -> list[str]:
    exe = shutil.which("docker.exe")
    if not exe:
        raise RuntimeError("Docker CLI is required")
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise RuntimeError("Unset Docker endpoint overrides for this disposable test")
    context = docker_call([exe], "context", "show")
    doc = json.loads(docker_call([exe], "context", "inspect", context))
    host = doc[0]["Endpoints"]["docker"]["Host"]
    if not re.fullmatch(r"npipe:////\./pipe/[A-Za-z0-9_.-]+", host, flags=re.I):
        raise RuntimeError("Only a local Windows Docker named pipe is supported")
    docker = [exe, "--context", context]
    if docker_call(docker, "info", "--format", "{{.OSType}}") != "linux":
        raise RuntimeError("Docker Linux Engine is required")
    return docker


def published_port(output: str) -> int:
    match = re.fullmatch(r"127\.0\.0\.1:(\d+)", output.strip())
    if not match or not 1 <= int(match.group(1)) <= 65535:
        raise ValueError("Disposable provider port must bind only to loopback")
    return int(match.group(1))


def provider_spec(mode: str, identity: str, password: str) -> tuple[list[str], dict, dict, str]:
    if mode == "postgres":
        env = {"POSTGRES_USER": "idm_ci", "POSTGRES_DB": "idm_stage1_ci", "POSTGRES_PASSWORD": password}
        args = ["-e", "POSTGRES_USER", "-e", "POSTGRES_DB", "-e", "POSTGRES_PASSWORD",
                "-p", "127.0.0.1::5432", PG_IMAGE]
        profile = {"storage": mode, "host": "127.0.0.1", "port": 0, "database": "idm_stage1_ci",
                   "username": "idm_ci", "password": password, "sslmode": "disable"}
        return args, env, profile, "5432/tcp"
    if mode == "s3":
        access = "idm_" + identity
        env = {"MINIO_ROOT_USER": access, "MINIO_ROOT_PASSWORD": password}
        args = ["-e", "MINIO_ROOT_USER", "-e", "MINIO_ROOT_PASSWORD", "-p", "127.0.0.1::9000",
                SILO_IMAGE, "server", "/data", "--console-address", ":9001"]
        profile = {"storage": mode, "endpoint": "", "bucket": "idm-cd-" + identity,
                   "prefix": "idm/v1", "region": "us-east-1", "access_key": access, "secret_key": password}
        return args, env, profile, "9000/tcp"
    raise ValueError("Unsupported provider")


def owned(docker: list[str], cid: str, identity: str) -> None:
    if not CID.fullmatch(cid):
        raise RuntimeError("Invalid disposable container ID")
    label = docker_call(docker, "inspect", "--format",
                        '{{index .Config.Labels "' + STORAGE_LABEL + '"}}', cid)
    if label != identity:
        raise RuntimeError("Container ownership not confirmed")


@contextmanager
def provider(docker: list[str], mode: str):
    identity = secrets.token_hex(12)
    name = "idm-cd-" + mode + "-" + identity
    args, env, profile, container_port = provider_spec(mode, identity, secrets.token_hex(24))
    cid = docker_call(docker, "run", "--rm", "-d", "--name", name,
                      "--label", STORAGE_LABEL + "=" + identity,
                      *args, env={**os.environ, **env}, timeout=300)
    # Do not stop by name or adopt anything returned by a foreign engine.
    owned(docker, cid, identity)
    try:
        port = published_port(docker_call(docker, "port", cid, container_port))
        if mode == "postgres":
            profile["port"] = port
            ready_args = ("pg_isready", "-h", "127.0.0.1", "-U", "idm_ci", "-d", "idm_stage1_ci")
        else:
            profile["endpoint"] = f"http://127.0.0.1:{port}"
            ready_args = ("silo", "healthcheck", "ready")
        deadline = time.monotonic() + 120
        while True:
            try:
                docker_call(docker, "exec", cid, *ready_args, timeout=10)
                with socket.create_connection(("127.0.0.1", port), timeout=3):
                    pass
                break
            except (RuntimeError, OSError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(1)
        yield profile, cid, identity
    finally:
        owned(docker, cid, identity)
        docker_call(docker, "stop", "--time", "5", cid, timeout=45)


# Run in a separate process with a newly created fixture .env. Initialization
# flags are enabled ONLY for containers this test just created.
FIXTURE = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from fastapi.testclient import TestClient
from app.core.config import get_settings
from app.main import create_app
from app.storage.installed_attach import check_existing
settings = get_settings()
state = Path.cwd()
domain = sys.argv[2]
if domain:
    settings = settings.model_copy(update={"auto_migrate": False, "s3_allow_initialize": False})
    check_existing(settings)
with TestClient(create_app(settings, job_handlers={})) as client:
    assert client.get("/api/v1/health/ready").json() == {"status": "ready"}
    if domain:
        response = client.get("/api/v1/domains/" + domain, headers={
            "Authorization": "Bearer " + settings.api_token.get_secret_value()})
        assert response.status_code == 200
        assert response.json()["slug"] == "distribution-acceptance"
"""


def fixture_check(state: Path, domain: str = "") -> None:
    result = subprocess.run([sys.executable, "-c", FIXTURE, str(ROOT / "backend"), domain],
                            cwd=state, env=clean_environment(state),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            check=False, timeout=180)
    if result.returncode != 0:
        raise RuntimeError("Provider fixture initialization/readback failed")


MANAGED_CHECKS = ("provisioned", "installed-attach", "container-restart-preserves-data",
                  "uninstall-preserves-provider", "disposable-cleanup")


def free_loopback_port() -> int:
    # Releasing a reservation can race; Docker must reject a conflicting bind.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def cleanup_managed_fixture(registry: Path, doc: dict) -> None:
    """Only for a fresh, successful --confirm-disposable acceptance fixture."""
    docker, context, engine = managed.local_docker()
    if (context, engine) != (doc["context"], doc["engine"]):
        raise RuntimeError("Managed fixture Docker Engine mismatch")
    if managed.owned_container(docker, doc) != "running":
        raise RuntimeError("Managed fixture unexpectedly stopped")
    managed.manage(registry, "stop", confirm_stop=True)
    if managed.owned_container(docker, doc) != "exited":
        raise RuntimeError("Managed fixture did not stop")
    # Exact immutable ID; no forced removal, no prune, no anonymous/foreign volumes.
    docker_call(docker, "rm", doc["container_id"], timeout=45)
    managed.owned_volume(docker, doc)
    _, volume = managed.names(doc["mode"], doc["identity"])
    docker_call(docker, "volume", "rm", volume, timeout=45)


def provision_recovered(registry, mode):
    from unittest.mock import patch

    write = managed.atomic_json

    def interrupt(path, doc):
        if path.name == managed.RECEIPT and doc.get("phase") == "ready":
            raise InterruptedError("QA injected interruption before publication commit")
        return write(path, doc)

    with patch.object(managed, "atomic_json", side_effect=interrupt):
        try:
            managed.provision(registry, mode, free_loopback_port(), confirm=True)
        except InterruptedError:
            pass
        else:
            raise RuntimeError("Provisioning interruption was not exercised")
    path = registry / managed.RECEIPT
    doc = json.loads(path.read_text(encoding="utf-8"))
    # The durable initialized phase must survive the injected interruption.
    if doc["phase"] != "initialized" or doc["status"] != "FAIL":
        raise RuntimeError("Interrupted provisioning did not retain recoverable receipt")
    from installed_permissions import assert_private_acl
    assert_private_acl(registry, path, registry / "profile.json", registry / "initialization-state",
                       registry / "initialization-state" / ".env")
    inspection = managed.inspect_registry(registry)
    if inspection["recovery"] != "REQUIRES_READ_ONLY_VALIDATION" or inspection["volume"] != "OWNED":
        raise RuntimeError("Partial provisioning diagnosis mismatch")
    before = (registry / "profile.json").read_bytes()
    recovered = managed.recover(registry, doc["identity"], confirm=True)
    if (recovered["status"] != "PASS" or recovered["phase"] != "ready"
            or recovered["container_id"] != doc["container_id"]
            or (registry / "profile.json").read_bytes() != before):
        raise RuntimeError("Recovery changed provider or credentials")
    assert_private_acl(registry, path, registry / "profile.json", registry / "initialization-state",
                       registry / "initialization-state" / ".env")
    if managed.inspect_registry(registry)["recovery"] != "NOT_NEEDED":
        raise RuntimeError("Recovered registry diagnosis mismatch")
    return recovered


def run_managed(archive: Path, commit: str, out: Path, record, record_canonical, record_privileges,
                record_recovery) -> None:
    for mode in ("postgres", "s3"):
        registry = out / ("managed-" + mode + "-private")
        root = out / ("managed-" + mode)
        doc = provision_recovered(registry, mode)
        record_recovery(mode)
        record(mode, "provisioned")
        try:
            # provision_recovered verifies the effective runtime credentials
            # in a sanitized child, and SILO additionally verifies IAM policy.
            if mode == "postgres":
                record_privileges("managed-postgres-restricted-role")
            else:
                record_privileges("managed-silo-restricted-policy")
            install(archive, root, commit, storage_profile=registry / "profile.json",
                    confirm_exclusive_storage=True, clients="web", expected_storage=mode)
            receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
            if receipt["commit"] != commit or receipt["storage"] != mode or receipt["client_mode"] != "web":
                raise RuntimeError("Managed installed provider identity mismatch")
            record(mode, "installed-attach")
            domain = check_http(root)
            # check_http stops IDM before a provider restart.
            if managed.manage(registry, "stop", confirm_stop=True)["state"] != "exited":
                raise RuntimeError("Managed provider stop failed")
            if managed.manage(registry, "start")["state"] != "running":
                raise RuntimeError("Managed provider start failed")
            check_http(root, domain)
            record(mode, "container-restart-preserves-data")
            from windows_canonical_fixture import run_canonical_graph
            record_canonical(mode, run_canonical_graph(root, out / ("graph-" + mode + "-private"), mode,
                                                       registry=registry))
            remove(root)
            if (state_of(root) / "data" / "idm.sqlite3").exists():
                raise RuntimeError("Unexpected SQLite fallback")
            if managed.manage(registry, "status")["state"] != "running":
                raise RuntimeError("Uninstall affected managed provider")
            fixture_check(registry / "initialization-state", domain)
            record(mode, "uninstall-preserves-provider")
            cleanup_managed_fixture(registry, doc)
            record(mode, "disposable-cleanup")
        finally:
            # Failed fixtures deliberately retain Docker resources and private evidence.
            if (root / "installation.json").is_file():
                manager(root, "stop")


def run(archive: Path, commit: str, out: Path) -> None:
    if os.name != "nt":
        raise RuntimeError("Windows only")
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    report = {"commit": commit, "status": "RUNNING", "checks": {}, "managed_checks": {},
              "canonical_checks": {}, "privilege_checks": {}, "recovery_checks": {}}
    summary = out / "summary.json"

    def record(mode, check):
        report["checks"].setdefault(mode, {})[check] = "PASS"
        atomic_json(summary, report)
        print(mode + ": " + check + " PASS", flush=True)

    def record_managed(mode, check):
        report["managed_checks"].setdefault(mode, {})[check] = "PASS"
        atomic_json(summary, report)
        print("managed " + mode + ": " + check + " PASS", flush=True)

    def record_recovery(mode):
        report["recovery_checks"][mode] = "PASS"
        atomic_json(summary, report)
        print("managed interrupted publication recovery " + mode + ": PASS", flush=True)

    def record_privileges(check):
        report["privilege_checks"][check] = "PASS"
        atomic_json(summary, report)
        print(check + ": PASS", flush=True)

    def record_canonical(mode, result):
        report["canonical_checks"][mode] = result
        atomic_json(summary, report)
        print("canonical " + mode + ": PASS", flush=True)

    try:
        report["provider_step"] = "zip-identity"
        if archive_identity(archive)[1] != commit:
            raise ValueError("ZIP identity mismatch")
        report["provider_step"] = "port-8000"
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1", 8000))
        report["provider_step"] = "local-docker"
        docker = local_docker()
        report.pop("provider_step")
        for mode in ("postgres", "s3"):
            report["active_mode"] = mode
            atomic_json(summary, report)
            root = out / mode
            private = out / (mode + "-private")
            private.mkdir(mode=0o700)
            protect_state(private)
            with provider(docker, mode) as (profile, cid, identity):
                profile_path = private / "profile.json"
                atomic_json(profile_path, profile)
                _, settings = load_profile(profile_path)
                settings.update(AUTO_MIGRATE="true" if mode == "postgres" else "false",
                                S3_ALLOW_INITIALIZE="true" if mode == "s3" else "false")
                fixture = private / "fixture-state"
                create_state(fixture, settings)
                fixture_check(fixture)
                record(mode, "initialized")
                try:
                    install(archive, root, commit, storage_profile=profile_path,
                            confirm_exclusive_storage=True, clients="web", expected_storage=mode)
                    receipt = json.loads((root / "installation.json").read_text(encoding="utf-8"))
                    if receipt["storage"] != mode or receipt["client_mode"] != "web":
                        raise RuntimeError("Installed provider identity mismatch")
                    record(mode, "installed-attach")
                    domain = check_http(root)
                    check_http(root, domain)
                    record(mode, "catalog-restart")
                    remove(root)
                    if (state_of(root) / "data" / "idm.sqlite3").exists():
                        raise RuntimeError("Unexpected SQLite fallback")
                    owned(docker, cid, identity)
                    fixture_check(fixture, domain)
                    record(mode, "uninstall-preserves-provider")
                finally:
                    if (root / "installation.json").is_file():
                        manager(root, "stop")
        report["active_mode"] = "managed"
        atomic_json(summary, report)
        run_managed(archive, commit, out, record_managed, record_canonical, record_privileges, record_recovery)
    except (Exception, KeyboardInterrupt) as exc:
        report.update(status="FAIL", error_type=type(exc).__name__)
        if isinstance(exc, OSError):
            for field in ("errno", "winerror"):
                if isinstance(getattr(exc, field, None), int):
                    report[field] = getattr(exc, field)
        acl_failure = safe_acl_failure(exc)
        if acl_failure is not None:
            report["acl_failure"] = acl_failure
        raise
    else:
        report["status"] = "PASS"
        report.pop("active_mode", None)
    finally:
        atomic_json(summary, report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--confirm-disposable", action="store_true", required=True)
    args = parser.parse_args(argv)
    try:
        run(args.archive, args.commit, args.out)
    except (Exception, KeyboardInterrupt) as exc:
        print("[INSTALLED PROVIDERS FAIL] " + (safe_acl_failure(exc) or type(exc).__name__), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

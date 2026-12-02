"""Stage 3-I real TCP fault acceptance on disposable PostgreSQL17 or SILO/S3.

Creates its own --rm Docker storage, isolated backend/credentials/ports, and
reuses the SQLite-proven actual socket-abort + lost-POST-reply scenario.
Does not connect to working Compose, databases, named Docker volumes or buckets.

Run from project root:
  python -m scripts.run_stage3_tcp_abort_provider --provider postgres
  python -m scripts.run_stage3_tcp_abort_provider --provider s3
"""
from __future__ import annotations

import argparse
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

# Existing provider utilities use top-level imports from this scripts directory.
# This path is the fixed location of our own source code, never a user input.
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import run_stage3_minio_acceptance as silo
import run_stage3_postgres_acceptance as pg
from scripts.run_stage3_h_provider_load import (
    configure_provider_env, start_container, verify_empty_provider,
)
from scripts.run_stage3_load import (
    PREFIX, clean_test_directory, print_sanitized_backend_tail,
)
from scripts.run_stage3_react_e2e import BACKEND, _ready, _spawn, _stop, free_port
from scripts.run_stage3_tcp_abort_sqlite import run_case
from scripts.stage3_h_resources import python_process_invocation

PROVIDERS = ("postgres", "s3")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=PROVIDERS, required=True)
    return parser.parse_args(argv)


def disposable_target(provider: str, identity: str) -> tuple[str, str, str]:
    """Generate only identities accepted by existing fail-closed Docker helpers."""
    if provider not in PROVIDERS or len(identity) != 12 or any(
        ch not in "0123456789abcdef" for ch in identity
    ):
        raise ValueError("Refusing non-disposable provider identity")
    name = ("idm-stage3-h-pg-" if provider == "postgres"
            else "idm-stage3-h-silo-") + identity
    bucket = name if provider == "s3" else ""
    prefix = "idm/stage3h/" + uuid4().hex
    return name, bucket, prefix


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker")
    if not docker:
        print("[STAGE3-I PROVIDER TCP FAIL] Docker CLI missing", file=sys.stderr)
        return 1

    password = secrets.token_hex(20)
    access = "idm3_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    token = "idm-stage3i-tcp-" + secrets.token_urlsafe(24)
    name, bucket, prefix = disposable_target(args.provider, uuid4().hex[:12])

    backend = None
    cid: str | None = None
    passed = False
    backend_clean = container_clean = files_clean = False
    phase = "initialize disposable provider"

    # Starts with run_stage3_load.PREFIX so only the existing bounded
    # test-directory cleanup routine may delete this owned directory.
    with tempfile.TemporaryDirectory(
        prefix=PREFIX + "tcp-", ignore_cleanup_errors=True,
    ) as folder:
        temporary = Path(folder).resolve()
        if (temporary.parent != Path(tempfile.gettempdir()).resolve()
                or not temporary.name.startswith(PREFIX + "tcp-")):
            raise RuntimeError("Refusing unexpected TCP acceptance temp directory")
        log = temporary / "tcp-provider-backend.log"
        try:
            phase = "Docker Engine readiness"
            pg._ensure_docker(docker)

            phase = "start disposable PostgreSQL17 or SILO container"
            cid = start_container(
                docker, args.provider, name, password, access, secret,
            )
            if args.provider == "postgres":
                port_store = pg._published_port(docker, cid)
                pg._await_ready(docker, cid)
            else:
                port_store = silo._port(docker, cid)
                silo._await_ready(docker, cid, port_store)

            port = free_port()
            base = f"http://127.0.0.1:{port}"
            environment = configure_provider_env(
                args.provider, db=temporary / "unused.sqlite3",
                token=token, api_port=port, store_port=port_store,
                password=password, access=access, secret=secret,
                bucket=bucket, prefix=prefix,
            )
            phase = "launch isolated loopback uvicorn"
            executable, environment = python_process_invocation(environment)
            backend = _spawn(
                [executable, "-m", "uvicorn", "app.main:app", "--host",
                 "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                cwd=BACKEND, env=environment, log=log,
            )
            _ready(base + "/api/v1/health/ready", process=backend,
                   name="isolated provider TCP-fault backend")

            phase = "attest new empty test-only provider"
            verify_empty_provider(
                base, token, args.provider, bucket=bucket, prefix=prefix,
            )
            print("[STAGE3-I PROVIDER TCP] Fresh isolated "
                  f"{args.provider} backend and store confirmed", flush=True)

            phase = "partial POST, lost reply after commit and aborted original GET"
            run_case(
                base, token, temporary, provider=args.provider,
                bucket=bucket, prefix=prefix,
            )
            if backend.poll() is not None:
                raise RuntimeError("Backend exited during provider TCP fault test")
            passed = True
        except Exception as exc:
            # Keep failure actionable without leaking disposable tokens, DSN,
            # filesystem paths or S3 credentials.
            message = str(exc)
            for sensitive in (token, password, access, secret,
                              str(temporary), str(log)):
                message = message.replace(sensitive, "[REDACTED]")
            print(f"[STAGE3-I PROVIDER TCP FAIL] provider={args.provider} "
                  f"phase={phase}: {type(exc).__name__}: {message[:350]}",
                  file=sys.stderr, flush=True)
        finally:
            backend_clean = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(
                    log, token, temporary,
                    extra_secrets=(password, access, secret),
                )
            if cid is None:
                container_clean = True
            else:
                try:
                    stopped = pg._docker(
                        docker, "stop", "--time", "5", cid, timeout=30,
                    )
                    container_clean = stopped.returncode == 0
                except (OSError, RuntimeError, subprocess.TimeoutExpired):
                    container_clean = False
                if not container_clean:
                    print("[STAGE3-I PROVIDER TCP FAIL] Inspect only the "
                          f"disposable container: docker ps -a --filter name={name}",
                          file=sys.stderr, flush=True)
            files_clean = backend_clean and clean_test_directory(temporary)
            if not files_clean:
                print("[STAGE3-I PROVIDER TCP FAIL] Owned temporary directory "
                      "cleanup unconfirmed", file=sys.stderr, flush=True)

    if passed and backend_clean and container_clean and files_clean:
        title = ("POSTGRESQL17" if args.provider == "postgres"
                 else "REAL SILO/S3")
        print("STAGE 3-I " + title
              + " REAL TCP FAULT AND COMMIT RECONCILIATION PASSED",
              flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

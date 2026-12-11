"""Stage 3-I first GUI sub-gate: real React browser on isolated PostgreSQL/SILO.

Reuses the already verified Stage3-F Playwright assets.spec.ts. This program
launches ONLY a new random-port disposable PostgreSQL17 or real SILO Docker
container, a separate Uvicorn and Vite, and tests the genuine browser
gallery flow. It fails closed unless BOTH direct HTTP and Vite proxy show
the expected empty test provider/bucket before any browser mutations.

SQLite is exercised separately by test_stage3_react_browser.cmd.
This is React UI E2E only, NOT PySide6 and NOT the full Stage 3-I matrix.
No developer Compose, existing data, named volume or GitHub Actions touched.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from uuid import uuid4

from stage4_gui_gate import ANNOTATION_SPEC, mandatory_browser_pass
import run_stage3_minio_acceptance as silo
import run_stage3_postgres_acceptance as pg
from run_stage3_h_provider_load import (
    configure_provider_env, start_container, verify_empty_provider,
)
from run_stage3_load import PREFIX, clean_test_directory, print_sanitized_backend_tail
from run_stage3_react_e2e import (
    ASSET_SPEC, BACKEND, FRONTEND, _read, _ready, _spawn, _stop, free_port,
)
from stage3_h_resources import python_process_invocation


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("postgres", "s3"), required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--annotations", action="store_true")
    group.add_argument("--datasets", action="store_true")
    group.add_argument("--jobs", action="store_true")
    return parser.parse_args(argv)


def assert_empty_provider_status(doc: dict, provider: str, *,
                                 bucket: str, prefix: str) -> None:
    if provider not in ("postgres", "s3"):
        raise ValueError("Unsupported provider")
    mode, storage = (("sql", "postgresql") if provider == "postgres"
                     else ("s3", "s3-compatible"))
    if (doc.get("mode") != mode or doc.get("provider") != storage
            or doc.get("state") != "ready"
            or type(doc.get("records_count")) is not int
            or type(doc.get("blobs_count")) is not int
            or doc["records_count"] != 0 or doc["blobs_count"] != 0):
        raise RuntimeError("Refusing an unexpected or nonempty API provider")
    if provider == "s3":
        details = doc.get("details", {})
        if (not isinstance(details, dict)
                or details.get("bucket") != bucket
                or details.get("prefix") != prefix):
            raise RuntimeError("Refusing unexpected S3 bucket or prefix")


def wait_isolated_proxy(base: str, token: str, proc: subprocess.Popen,
                        provider: str, *, bucket: str, prefix: str,
                        timeout: float = 50.0) -> None:
    """Retry proxy cold start but immediately reject any wrong backend."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("Isolated frontend/backend exited")
        try:
            status, raw = _read(f"{base}/api/v1/storage/status", token)
            if status != 200:
                raise RuntimeError("Unexpected protected status HTTP code")
            doc = json.loads(raw)
            assert_empty_provider_status(
                doc, provider, bucket=bucket, prefix=prefix)
            return
        except HTTPError as exc:
            if exc.code not in (502, 503, 504):
                raise RuntimeError(
                    "Protected provider attestation returned wrong HTTP code"
                ) from exc
        except (URLError, OSError, TimeoutError):
            pass
        time.sleep(0.5)
    raise RuntimeError("Isolated provider status did not become ready")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker")
    node = shutil.which("node.exe" if sys.platform == "win32" else "node")
    vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
    playwright = FRONTEND / "node_modules" / "@playwright" / "test" / "cli.js"
    if not docker or not node or not vite.is_file() or not playwright.is_file():
        print("[STAGE3-I REACT FAIL] Missing Docker, Node, Vite or Playwright",
              file=sys.stderr)
        return 1
    unique = uuid4().hex[:12]
    container_name = (
        "idm-stage3-h-pg-" if args.provider == "postgres"
        else "idm-stage3-h-silo-") + unique
    bucket = container_name if args.provider == "s3" else ""
    prefix = "idm/stage3h/" + uuid4().hex
    token = "idm-stage3i-react-" + secrets.token_urlsafe(24)
    password = secrets.token_hex(20)
    access = "idm3_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    backend = frontend = None
    cid = None
    passed = False
    container_clean = process_clean = temp_clean = False
    phase = "preflight"
    with tempfile.TemporaryDirectory(
        prefix=PREFIX, ignore_cleanup_errors=True
    ) as folder:
        temp = Path(folder).resolve()
        backend_log = temp / "backend.log"
        vite_log = temp / "vite.log"
        try:
            pg._ensure_docker(docker)
            phase = "isolated Docker"
            cid = start_container(
                docker, args.provider, container_name, password, access, secret)
            if args.provider == "postgres":
                store_port = pg._published_port(docker, cid)
                pg._await_ready(docker, cid)
            else:
                store_port = silo._port(docker, cid)
                silo._await_ready(docker, cid, store_port)

            api_port = free_port()
            vite_port = free_port()
            while vite_port == api_port:
                vite_port = free_port()
            api_url = f"http://127.0.0.1:{api_port}"
            ui_url = f"http://127.0.0.1:{vite_port}"
            env = configure_provider_env(
                args.provider, db=temp / "forbidden.sqlite3", token=token,
                api_port=api_port, store_port=store_port, password=password,
                access=access, secret=secret, bucket=bucket, prefix=prefix)
            phase = "standalone Uvicorn"
            if args.jobs:
                env["IDM_GUI_TEST_ROOT"] = str(temp)
            executable, backend_env = python_process_invocation(env)
            backend = _spawn(
                [executable, "-m", "uvicorn", * (["tests.support.stage6_gui_server:create", "--factory"] if args.jobs else ["app.main:app"]),
                 "--host", "127.0.0.1", "--port", str(api_port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=backend_env, log=backend_log)
            _ready(api_url + "/api/v1/health/ready",
                   process=backend, name="provider backend")
            verify_empty_provider(
                api_url, token, args.provider, bucket=bucket, prefix=prefix)
            wait_isolated_proxy(
                api_url, token, backend, args.provider,
                bucket=bucket, prefix=prefix)

            phase = "standalone Vite"
            frontend = _spawn(
                [node, str(vite), "--host", "127.0.0.1",
                 "--port", str(vite_port), "--strictPort"],
                cwd=FRONTEND, env=env, log=vite_log)
            _ready(ui_url + "/", process=frontend, name="Vite")
            phase = "verify Vite API proxy is empty correct provider"
            wait_isolated_proxy(
                ui_url, token, frontend, args.provider,
                bucket=bucket, prefix=prefix)
            print(
                f"[STAGE3-I REACT] Fresh {args.provider} store and Vite "
                "API proxy verified; running Chromium Asset gallery E2E",
                flush=True)
            phase = "real Chromium Playwright gallery"
            test_env = {
                **env,
                "IDM_E2E_TOKEN": token,
                "IDM_E2E_BASE_URL": ui_url,
                "IDM_E2E_PROFILE": args.provider,
                "IDM_E2E_CATALOG": "0",
                "IDM_E2E_STAGE3_ISOLATED": "1",
            }
            command = [node, str(playwright), "test", ASSET_SPEC, "--workers=1"]
            report = temp / "annotation-e2e.xml"
            if args.annotations or args.datasets or args.jobs:
                command[3] = 'tests/e2e/jobs.spec.ts' if args.jobs else 'tests/e2e/datasets.spec.ts' if args.datasets else ANNOTATION_SPEC
                command.append("--reporter=list,junit")
                test_env["PLAYWRIGHT_JUNIT_OUTPUT_FILE"] = str(report)
            completed = subprocess.run(command, cwd=FRONTEND, env=test_env, check=False, timeout=240)
            passed = completed.returncode == 0 and (not (args.annotations or args.datasets or args.jobs) or mandatory_browser_pass(report, 'Stage 6 embedded jobs workspace' if args.jobs else 'Stage 5 embedded dataset workspace' if args.datasets else 'Stage 4 embedded annotation workspace'))
            if not passed:
                print("[STAGE3-I REACT FAIL] Chromium gallery E2E failed",
                      file=sys.stderr)
        except (RuntimeError, ValueError, TypeError, OSError, HTTPError,
                URLError, json.JSONDecodeError,
                subprocess.TimeoutExpired) as exc:
            msg = str(exc)
            for part in (token, password, access, secret, str(temp)):
                if part:
                    msg = msg.replace(part, "[REDACTED]")
            print(
                f"[STAGE3-I REACT FAIL] provider={args.provider} "
                f"phase={phase}: {type(exc).__name__}: {msg[:300]}",
                file=sys.stderr, flush=True)
        finally:
            frontend_stopped = _stop(frontend)
            backend_stopped = _stop(backend)
            process_clean = frontend_stopped and backend_stopped
            if not passed:
                print_sanitized_backend_tail(
                    backend_log, token, temp,
                    extra_secrets=(password, access, secret))
                # Vite error excerpt is deliberately not printed: some Vite
                # logs may contain the temporary API URL/token on failures.
            if cid is not None:
                try:
                    result = pg._docker(
                        docker, "stop", "--time", "5", cid, timeout=30)
                    container_clean = result.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    container_clean = False
                if not container_clean:
                    print(
                        "[STAGE3-I REACT FAIL] Check test-only container: "
                        f"docker ps -a --filter name={container_name}",
                        file=sys.stderr, flush=True)
            else:
                container_clean = True
            temp_clean = (
                clean_test_directory(temp) if process_clean else False)
            if not temp_clean:
                print(
                    "[STAGE3-I REACT FAIL] Temporary file cleanup unconfirmed",
                    file=sys.stderr, flush=True)
    if passed and container_clean and process_clean and temp_clean:
        print(
            ("STAGE 6 REACT " if args.jobs else "STAGE 5 REACT " if args.datasets else "STAGE 4 REACT " if args.annotations else "STAGE 3-I REACT ")
            + ("POSTGRESQL17" if args.provider == "postgres"
               else "REAL SILO/S3")
            + (" JOBS E2E PASSED" if args.jobs else " DATASET E2E PASSED" if args.datasets else " ANNOTATION E2E PASSED" if args.annotations else " ISOLATED BROWSER GALLERY E2E PASSED"),
            flush=True,
        )
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

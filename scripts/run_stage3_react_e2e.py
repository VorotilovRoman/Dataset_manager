"""Run the Stage 3-F React Playwright test against an isolated temporary SQLite.

Starts its own uvicorn and Vite on randomly selected loopback ports, verifies
the Vite API proxy with an ephemeral token and empty sqlite store, runs ONLY
assets.spec.ts, then stops ONLY the processes it created. Existing 8000/5173
services, .env profiles, Compose, S3 and project databases are untouched.

No test writes to a developer database, even when local services are active.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
TIMEOUT_SECONDS = 60
ASSET_SPEC = "tests/e2e/assets.spec.ts"


def free_port() -> int:
    """Reserve a candidate port for our own process (never use fixed 8000/5173)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    if port in {8000, 5173}:
        return free_port()
    return port


def isolated_env(database: Path, token: str, api_port: int) -> dict[str, str]:
    if not database.is_absolute() or database.exists():
        raise ValueError("Expected a fresh absolute temporary SQLite path")
    env = os.environ.copy()
    # Pydantic Settings env variables override the developer's .env.
    env.update({
        "PYTHONNOUSERSITE": "1",
        "STORAGE_MODE": "sql",
        "DATABASE_URL": f"sqlite:///{database.as_posix()}",
        "API_TOKEN": token,
        "AUTO_MIGRATE": "true",
        "LOCAL_DOCKER_AUTOSTART": "false",
        "LOCAL_DOCKER_AUTOCREATE": "false",
        "VITE_API_TARGET": f"http://127.0.0.1:{api_port}",
    })
    return env


def _read(url: str, token: str | None = None) -> tuple[int, bytes]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    request = Request(url, headers=headers)
    with urlopen(request, timeout=5) as response:
        return response.status, response.read(64 * 1024)


def _ready(url: str, *, process: subprocess.Popen[bytes], name: str) -> None:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Isolated {name} exited unexpectedly (code {process.returncode})")
        try:
            status, body = _read(url)
            if status == 200 and len(body) > 0:
                return
        except (HTTPError, URLError, OSError, TimeoutError):
            pass
        time.sleep(0.35)
    raise RuntimeError(f"Isolated {name} did not become ready")


def _verify_proxy(url: str, token: str) -> None:
    """Fail closed if Vite proxies to any nonempty/non-SQL backend."""
    status, raw = _read(f"{url}/api/v1/storage/status", token=token)
    data = json.loads(raw)
    if status != 200 or any((
        data.get("mode") != "sql",
        data.get("provider") != "sqlite",
        data.get("records_count") != 0,
        data.get("blobs_count") != 0,
    )):
        raise RuntimeError("Vite is not connected to the empty disposable SQLite backend")


def _wait_for_proxy(
    url: str, token: str, *,
    process: subprocess.Popen[bytes],
    timeout_seconds: float = 45,
    label: str = "Vite API proxy",
) -> None:
    """Allow slow Windows Vite cold-start without accepting a foreign backend.

    Only transient transport failures and proxy 502/503/504 are retried.
    Any successful response from a nonempty/wrong provider is rejected
    immediately; HTTP 401 and other unexpected codes also fail closed.
    """
    deadline = time.monotonic() + timeout_seconds
    attempts = 0
    last_error = "no response"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"Isolated {label} exited before protected API status was ready "
                f"(code {process.returncode})"
            )
        attempts += 1
        try:
            _verify_proxy(url, token)
            print(
                f"[STAGE3 REACT E2E] Verified isolated SQLite: {label} "
                f"(attempt {attempts})", flush=True,
            )
            return
        except HTTPError as exc:
            if exc.code not in (502, 503, 504):
                raise RuntimeError(
                    f"Isolated {label} returned HTTP {exc.code}; "
                    "refusing to run browser tests"
                ) from exc
            last_error = f"HTTP {exc.code}"
        except (URLError, TimeoutError, OSError) as exc:
            # Cold proxy startup can exceed an individual HTTP timeout.
            last_error = type(exc).__name__
        time.sleep(0.5)
    raise RuntimeError(
        f"Isolated {label} not ready after {attempts} attempts; "
        f"last transient error: {last_error}"
    )


def _spawn(cmd: list[str], *, cwd: Path, env: dict[str, str], log: Path) -> subprocess.Popen[bytes]:
    with log.open("wb") as stream:
        return subprocess.Popen(
            cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=stream, stderr=subprocess.STDOUT,
        )


def _server_snapshot(name: str, proc: subprocess.Popen[bytes], port: int) -> None:
    """Inspect our child before teardown, without replaying any HTTP request."""
    code = proc.poll()
    tcp = "not-probed"
    if code is None:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                tcp = "connected"
        except OSError as exc:
            tcp = f"{type(exc).__name__}({getattr(exc, 'winerror', None) or exc.errno})"
        code = proc.poll()
    state = "running" if code is None else f"exit={code} (0x{code & 0xffffffff:08X})"
    print(f"[SERVER BEFORE STOP] {name} pid={proc.pid} port={port} {state} tcp={tcp}",
          file=sys.stderr, flush=True)


def _stop(proc: subprocess.Popen[bytes] | None) -> bool:
    if proc is None or proc.poll() is not None:
        return True
    try:
        proc.terminate()
        proc.wait(timeout=8)
        return True
    except (OSError, subprocess.TimeoutExpired):
        try:
            proc.kill()
            proc.wait(timeout=5)
            return True
        except (OSError, subprocess.TimeoutExpired):
            return False


def _tail(log: Path, token: str) -> None:
    try:
        text = log.read_text(encoding="utf-8", errors="replace")[-1600:]
        if text.strip():
            print(f"[STAGE3 REACT E2E] {log.name} tail:\n{text.replace(token, '[REDACTED]')}",
                  file=sys.stderr)
    except OSError:
        pass


def _cleanup_isolated_directory(
    directory: Path, *, attempts: int = 12, delay_seconds: float = 0.75,
) -> bool:
    """Remove only our TemporaryDirectory, retrying transient Windows locks.

    SQLite and antivirus/file indexers can release a file handle slightly after
    uvicorn exits. Never report the full runner PASS if cleanup is incomplete.
    """
    tmp_root = Path(tempfile.gettempdir()).resolve()
    if (directory.parent != tmp_root
            or not directory.name.startswith("idm-stage3-react-e2e-")):
        raise ValueError("Refusing cleanup outside our isolated test directory")
    if attempts < 1:
        raise ValueError("attempts must be positive")
    for attempt in range(1, attempts + 1):
        try:
            shutil.rmtree(directory)
            if attempt > 1:
                print(
                    f"[STAGE3 REACT E2E] Temporary file lock released "
                    f"(cleanup attempt {attempt})", flush=True,
                )
            return True
        except FileNotFoundError:
            return True
        except OSError as exc:
            # Windows WinError 32 (sharing violation), 5 (access denied),
            # and portable EACCES/EPERM are retried; other failures fail fast.
            import errno
            transient = (
                isinstance(exc, PermissionError)
                or getattr(exc, "winerror", None) in (5, 32)
                or exc.errno in (errno.EACCES, errno.EPERM)
            )
            if not transient:
                print(
                    f"[STAGE3 REACT E2E FAIL] Temporary cleanup error: "
                    f"{type(exc).__name__}: {exc}", file=sys.stderr,
                    flush=True,
                )
                return False
            if attempt < attempts:
                print(
                    f"[STAGE3 REACT E2E] Temporary SQLite/file still locked; "
                    f"cleanup retry {attempt}/{attempts}", flush=True,
                )
                time.sleep(delay_seconds)
            else:
                print(
                    f"[STAGE3 REACT E2E FAIL] Temporary SQLite/file remains "
                    f"locked after {attempts} attempts: {directory}. "
                    f"Delete this test-only directory when Windows releases it. "
                    f"Last error: {type(exc).__name__} (WinError "
                    f"{getattr(exc, 'winerror', None)})",
                    file=sys.stderr, flush=True,
                )
                return False
    return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--annotations", action="store_true")
    group.add_argument("--datasets", action="store_true")
    group.add_argument("--jobs", action="store_true")
    args = parser.parse_args([] if argv is None else argv)
    if args.annotations or args.datasets or args.jobs:
        # Imported only for the Stage 4 mode; preserve isolated legacy runner imports.
        from stage4_gui_gate import ANNOTATION_SPEC, mandatory_browser_pass
    node = shutil.which("node.exe" if sys.platform == "win32" else "node")
    if not node:
        print("[STAGE3 REACT E2E FAIL] Node.js is missing", file=sys.stderr)
        return 1
    vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
    playwright = FRONTEND / "node_modules" / "@playwright" / "test" / "cli.js"
    if not vite.is_file() or not playwright.is_file():
        print("[STAGE3 REACT E2E FAIL] Missing Vite/Playwright; run npm ci in frontend",
              file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="idm-stage3-react-e2e-", ignore_cleanup_errors=True) as directory:
        temp = Path(directory).resolve()
        database = temp / "assets-test.sqlite3"
        token = "idm-stage3-" + secrets.token_urlsafe(24)
        api_port = free_port()
        vite_port = free_port()
        while vite_port == api_port:
            vite_port = free_port()
        env = isolated_env(database, token, api_port)
        if args.jobs:
            env["IDM_GUI_TEST_ROOT"] = str(temp)
        base = f"http://127.0.0.1:{vite_port}"
        api: subprocess.Popen[bytes] | None = None
        frontend: subprocess.Popen[bytes] | None = None
        backend_log, vite_log = temp / "backend.log", temp / "vite.log"
        passed = False
        cleaned = True
        phase = "backend readiness"

        try:
            print("[STAGE3 REACT E2E] Starting temporary SQLite backend and Vite",
                  flush=True)
            # Own the actual Windows interpreter, not the venv redirector.
            from stage3_h_resources import python_process_invocation
            exe, child = python_process_invocation(env)
            api = _spawn(
                [exe, "-X", "faulthandler", "-m", "uvicorn", * (["tests.support.stage6_gui_server:create", "--factory"] if args.jobs else ["app.main:app"]),
                 "--host", "127.0.0.1", "--port", str(api_port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=child, log=backend_log,
            )
            _ready(f"http://127.0.0.1:{api_port}/api/v1/health/ready",
                   process=api, name="backend")
            print("[STAGE3 REACT E2E] Temporary backend ready", flush=True)
            phase = "direct backend protected storage attestation"
            _wait_for_proxy(
                f"http://127.0.0.1:{api_port}", token,
                process=api, label="backend", timeout_seconds=45,
            )

            phase = "Vite readiness"
            frontend = _spawn(
                [node, str(vite), "--host", "127.0.0.1",
                 "--port", str(vite_port), "--strictPort"],
                cwd=FRONTEND, env=env, log=vite_log,
            )
            _ready(base + "/", process=frontend, name="Vite")
            print("[STAGE3 REACT E2E] Temporary Vite ready", flush=True)
            phase = "isolated SQLite API proxy attestation"
            _wait_for_proxy(
                base, token, process=frontend, label="Vite API proxy",
                timeout_seconds=45,
            )
            print("[STAGE3 REACT E2E] Isolated API proxy verified: empty SQLite, "
                  "new random port and token", flush=True)
            e2e_env = {
                **env,
                "IDM_E2E_TOKEN": token,
                "IDM_E2E_BASE_URL": base,
                "IDM_E2E_PROFILE": "sqlite",
                "IDM_E2E_CATALOG": "0",
                "IDM_E2E_STAGE3_ISOLATED": "1",
            }
            phase = "Chromium Playwright gallery test"
            print("[STAGE3 REACT E2E] Running real Chromium gallery test", flush=True)
            command = [node, str(playwright), "test", ASSET_SPEC, "--workers=1"]
            report = temp / "annotation-e2e.xml"
            if args.annotations or args.datasets or args.jobs:
                command[3] = 'tests/e2e/jobs.spec.ts' if args.jobs else 'tests/e2e/datasets.spec.ts' if args.datasets else ANNOTATION_SPEC
                command.append("--reporter=list,junit")
                e2e_env["PLAYWRIGHT_JUNIT_OUTPUT_FILE"] = str(report)
            result = subprocess.run(command, cwd=FRONTEND, env=e2e_env, check=False, timeout=240)
            passed = result.returncode == 0 and (not (args.annotations or args.datasets or args.jobs) or mandatory_browser_pass(report, 'Stage 6 embedded jobs workspace' if args.jobs else 'Stage 5 embedded dataset workspace' if args.datasets else 'Stage 4 embedded annotation workspace'))
        except (OSError, RuntimeError, ValueError, HTTPError, URLError,
                subprocess.TimeoutExpired) as exc:
            print(f"[STAGE3 REACT E2E FAIL] phase={phase}: "
                  f"{type(exc).__name__}: {str(exc).replace(token, '[REDACTED]')}",
                  file=sys.stderr, flush=True)
        finally:
            # Neither PID originates from a developer service, and we never
            # enumerate/kill unrelated processes or touch fixed ports.
            if not passed:
                if frontend is not None:
                    _server_snapshot("Vite", frontend, vite_port)
                if api is not None:
                    _server_snapshot("SQLite backend", api, api_port)
            frontend_clean = _stop(frontend)
            backend_clean = _stop(api)
            if not passed:
                _tail(backend_log, token)
                _tail(vite_log, token)
            if frontend_clean and backend_clean:
                print("[STAGE3 REACT E2E] Temporary backend and Vite stopped",
                      flush=True)
                # Do this *after* the server processes exit. Windows can
                # temporarily hold sqlite3 handles during/after shutdown.
                files_clean = _cleanup_isolated_directory(temp)
            else:
                files_clean = False
                print(
                    "[STAGE3 REACT E2E FAIL] Child process cleanup not confirmed; "
                    "keeping test files for safe manual inspection.",
                    file=sys.stderr, flush=True,
                )
            cleaned = frontend_clean and backend_clean and files_clean

    if passed and cleaned:
        print("STAGE 6 REACT SQLITE JOBS E2E PASSED" if args.jobs else "STAGE 5 REACT SQLITE DATASET E2E PASSED" if args.datasets else "STAGE 4 REACT SQLITE ANNOTATION E2E PASSED" if args.annotations else
              "STAGE 3-F REACT ISOLATED BROWSER ACCEPTANCE PASSED", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

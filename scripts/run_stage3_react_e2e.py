"""Run the Stage 3-F React Playwright test against an isolated temporary SQLite.

Starts its own uvicorn and Vite on randomly selected loopback ports, verifies
the Vite API proxy with an ephemeral token and empty sqlite store, runs ONLY
assets.spec.ts, then stops ONLY the processes it created. Existing 8000/5173
services, .env profiles, Compose, S3 and project databases are untouched.

No test writes to a developer database, even when local services are active.
"""
from __future__ import annotations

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
    with urlopen(request, timeout=2) as response:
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


def _spawn(cmd: list[str], *, cwd: Path, env: dict[str, str], log: Path) -> subprocess.Popen[bytes]:
    with log.open("wb") as stream:
        return subprocess.Popen(
            cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=stream, stderr=subprocess.STDOUT,
        )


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


def main() -> int:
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

    with tempfile.TemporaryDirectory(prefix="idm-stage3-react-e2e-") as directory:
        temp = Path(directory).resolve()
        database = temp / "assets-test.sqlite3"
        token = "idm-stage3-" + secrets.token_urlsafe(24)
        api_port = free_port()
        vite_port = free_port()
        while vite_port == api_port:
            vite_port = free_port()
        env = isolated_env(database, token, api_port)
        base = f"http://127.0.0.1:{vite_port}"
        api: subprocess.Popen[bytes] | None = None
        frontend: subprocess.Popen[bytes] | None = None
        backend_log, vite_log = temp / "backend.log", temp / "vite.log"
        passed = False
        cleaned = True

        try:
            print("[STAGE3 REACT E2E] Starting temporary SQLite backend and Vite",
                  flush=True)
            api = _spawn(
                [sys.executable, "-m", "uvicorn", "app.main:app",
                 "--host", "127.0.0.1", "--port", str(api_port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=env, log=backend_log,
            )
            _ready(f"http://127.0.0.1:{api_port}/api/v1/health/ready",
                   process=api, name="backend")

            frontend = _spawn(
                [node, str(vite), "--host", "127.0.0.1",
                 "--port", str(vite_port), "--strictPort"],
                cwd=FRONTEND, env=env, log=vite_log,
            )
            _ready(base + "/", process=frontend, name="Vite")
            _verify_proxy(base, token)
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
            print("[STAGE3 REACT E2E] Running real Chromium gallery test", flush=True)
            result = subprocess.run(
                [node, str(playwright), "test", ASSET_SPEC, "--workers=1"],
                cwd=FRONTEND, env=e2e_env, check=False, timeout=240,
            )
            passed = result.returncode == 0
        except (OSError, RuntimeError, ValueError, HTTPError, URLError,
                subprocess.TimeoutExpired) as exc:
            print(f"[STAGE3 REACT E2E FAIL] {type(exc).__name__}: {str(exc).replace(token, '[REDACTED]')}",
                  file=sys.stderr, flush=True)
        finally:
            # Neither PID originates from a developer service, and we never
            # enumerate/kill unrelated processes or touch fixed ports.
            frontend_clean = _stop(frontend)
            backend_clean = _stop(api)
            cleaned = frontend_clean and backend_clean
            if not passed:
                _tail(backend_log, token)
                _tail(vite_log, token)
            if not cleaned:
                print("[STAGE3 REACT E2E FAIL] Could not confirm test process cleanup; "
                      "the temporary SQLite directory may remain locked.",
                      file=sys.stderr, flush=True)
            else:
                print("[STAGE3 REACT E2E] Temporary backend and Vite stopped",
                      flush=True)

    if passed and cleaned:
        print("STAGE 3-F REACT ISOLATED BROWSER ACCEPTANCE PASSED", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

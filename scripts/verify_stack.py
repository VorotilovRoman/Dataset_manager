"""HTTP smoke test of the *running* backend and (optionally) Vite frontend.

Checks that server actually uses the selected .env mode, not merely that .env
contains a valid string. Only disposable self-test objects are created.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_profiles import active_mode, read_env  # noqa: E402


class VerificationError(RuntimeError):
    pass


def expected_identity(env: dict[str, str]) -> tuple[str, str]:
    profile = active_mode(env)
    if profile == "unknown":
        raise VerificationError(".env has an unknown STORAGE_MODE or DATABASE_URL")
    return ("s3", "s3-compatible") if profile == "s3" else ("sql", "postgresql" if profile == "postgres" else "sqlite")


def assert_status(status: dict, env: dict[str, str]) -> None:
    mode, provider = expected_identity(env)
    for key, value in (("mode", mode), ("provider", provider), ("state", "ready"), ("schema_version", 1)):
        if status.get(key) != value:
            raise VerificationError(f"Backend {key} mismatch: expected {value!r}, got {status.get(key)!r}. Restart backend after switching storage.")


def assert_probe(probe: dict) -> None:
    required = {"metadata_write_read", "binary_write_read", "sha256_equality", "cleanup"}
    if probe.get("ok") is not True or probe.get("metadata_valid") is not True or probe.get("binary_valid") is not True:
        raise VerificationError("Storage self-test did not confirm JSON/binary integrity")
    if not isinstance(probe.get("checks"), list) or not required.issubset(probe["checks"]):
        raise VerificationError("Storage self-test did not report all required checks")
    if not re.fullmatch(r"[0-9a-f]{64}", probe.get("sha256", "")):
        raise VerificationError("Storage self-test returned an invalid SHA-256 digest")


def request(
    url: str, token: str = "", method: str = "GET", *, accept: str = "application/json"
) -> tuple[int, str]:
    # Vite serves index.html for browser-like Accept headers (text/html or */*).
    # Sending application/json for the SPA document can produce HTTP 404.
    headers = {"Accept": accept}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, headers=headers, method=method)
    try:
        with urlopen(req, timeout=10) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except (URLError, TimeoutError) as exc:
        raise VerificationError(f"Cannot connect to {url}: {exc}") from exc


def assert_frontend_html(status: int, html: str) -> None:
    """Reject arbitrary services that happen to listen on the Vite port."""
    markers = ('<title>Image Dataset Manager</title>', 'id="root"', 'src="/src/main.tsx"')
    if status != 200 or not all(marker in html for marker in markers):
        raise VerificationError(
            "Port 5173 does not serve this project's React/Vite page. "
            "test_storage.cmd starts Vite automatically if the port is free; "
            "otherwise stop the unrelated server first."
        )


def verify(base: str, frontend: str, env: dict[str, str], include_frontend: bool = True) -> dict:
    token = env.get("API_TOKEN", "")
    if not token or len(token) < 12:
        raise VerificationError("Missing or short API_TOKEN in .env")
    root = base.rstrip("/") + "/api/v1"
    status, body = request(root + "/health/live")
    if status != 200 or json.loads(body).get("status") != "alive":
        raise VerificationError("Backend liveness failed")
    status, body = request(root + "/health/ready")
    if status != 200 or json.loads(body).get("status") != "ready":
        raise VerificationError("Backend storage readiness failed")
    status, _ = request(root + "/storage/status")
    if status != 401:
        raise VerificationError("Storage API must reject missing API token with 401")
    status, body = request(root + "/storage/status", token)
    if status != 200:
        raise VerificationError(f"Storage status API returned HTTP {status}")
    reported = json.loads(body)
    assert_status(reported, env)
    status, body = request(root + "/storage/self-test", token, method="POST")
    if status != 200:
        raise VerificationError(f"Storage self-test returned HTTP {status}")
    probe = json.loads(body)
    assert_probe(probe)
    if include_frontend:
        status, html = request(frontend.rstrip("/") + "/", accept="text/html")
        assert_frontend_html(status, html)
        # Browser click + API through Vite proxy is tested separately by Playwright.
    return {"ok": True, "mode": reported["mode"], "provider": reported["provider"],
            "schema_version": reported["schema_version"], "api": "passed", "frontend_http": "passed" if include_frontend else "skipped",
            "sha256_valid": True}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    parser.add_argument("--frontend", default="http://127.0.0.1:5173")
    parser.add_argument("--skip-frontend", action="store_true")
    args = parser.parse_args()
    try:
        result = verify(args.backend, args.frontend, read_env(args.root / ".env"), not args.skip_frontend)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (VerificationError, json.JSONDecodeError, ValueError) as exc:
        print(f"Verification FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Portable local/PyCharm launcher with storage preflight before Uvicorn starts.

Docker Compose runs Uvicorn directly; Compose handles its own service dependencies.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Image Dataset Manager local backend")
    parser.add_argument("--preflight-only", action="store_true", help="Check selected storage then exit")
    parser.add_argument("--no-docker", action="store_true", help="Never start local Docker containers")
    parser.add_argument("--allow-create", action="store_true", help="Permit creation of a missing project container")
    args = parser.parse_args(argv)

    os.chdir(ROOT)  # SQLite relative paths and Alembic are resolved from the project root
    try:
        from app.core.config import get_settings
        from app.core.preflight import PreflightError, run_preflight
        settings = get_settings()
        print("[Preflight] " + run_preflight(
            settings, root=ROOT, allow_docker=False if args.no_docker else None,
            allow_create=True if args.allow_create else None,
        ), flush=True)
    except Exception as exc:
        # Never expose credentials/connection strings from library exception messages.
        from app.core.preflight import PreflightError
        if isinstance(exc, PreflightError):
            print(f"[Preflight ERROR] {exc}", file=sys.stderr, flush=True)
        else:
            print("[Preflight ERROR] Invalid configuration or startup dependency. "
                  "Check .env, Python dependencies and local storage profile.", file=sys.stderr, flush=True)
        return 2

    if args.preflight_only:
        return 0
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True,
                reload_dirs=[str(ROOT / "backend")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

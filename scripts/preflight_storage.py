"""Shared preflight entrypoint for storage switchers (no .env change on failure)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check local/remote storage before switching")
    parser.add_argument("--mode", required=True, choices=("sqlite", "postgres", "s3"))
    parser.add_argument("--no-docker", action="store_true")
    parser.add_argument("--allow-create", action="store_true")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    try:
        from app.core.config import Settings
        from app.core.preflight import PreflightError, run_preflight
        import storage_profiles

        private = ROOT / "config" / "storage-profiles.local.json"
        template = ROOT / "config" / "storage-profiles.example.json"
        profiles = storage_profiles.initialize(template, private, ROOT / ".env")
        selected = {k.lower(): v for k, v in storage_profiles.selected_settings(args.mode, profiles).items()}
        settings = Settings(**selected)
        result = run_preflight(settings, root=ROOT,
                               allow_docker=not args.no_docker,
                               allow_create=True if args.allow_create else None)
        print("[Preflight] " + result, flush=True)
        return 0
    except Exception as exc:
        from app.core.preflight import PreflightError
        if isinstance(exc, PreflightError):
            print(f"[Preflight ERROR] {exc}", file=sys.stderr, flush=True)
        else:
            print("[Preflight ERROR] Could not validate the selected profile. "
                  "Check config/storage-profiles.local.json and .env.", file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

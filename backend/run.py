"""Portable local/PyCharm launcher with storage preflight before Uvicorn starts.

Docker Compose runs Uvicorn directly; Compose handles its own service dependencies.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def verify_installed_state(root: Path, state: Path) -> None:
    """Validate before preflight and again under the managed lifecycle lock."""
    scripts = root / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from installed_state import resolve_state

    receipt_path = root.parents[1] / "installation.json"
    if receipt_path.is_symlink():
        raise ValueError("Unsafe installation receipt")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if (receipt.get("version") != root.name or receipt.get("commit") != manifest.get("commit")
            or resolve_state(root.parents[1], receipt) != state):
        raise ValueError("Installed version or state is no longer active")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Image Dataset Manager local backend")
    parser.add_argument("--preflight-only", action="store_true", help="Check selected storage then exit")
    parser.add_argument("--no-docker", action="store_true", help="Never start local Docker containers")
    parser.add_argument("--allow-create", action="store_true", help="Permit creation of a missing project container")
    parser.add_argument("--production", action="store_true", help="Serve compiled React without reload")
    parser.add_argument("--state-root", type=Path, help="Persistent state directory (production only)")
    parser.add_argument("--managed-instance", help=argparse.SUPPRESS)
    parser.add_argument("--managed-port", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.managed_port is not None and not args.managed_instance:
        parser.error("A managed port requires a managed instance")
    if args.managed_instance:
        from idm_lifecycle import MANAGED_PORTS, PORT, HOST
        port = PORT if args.managed_port is None else args.managed_port
        if port not in MANAGED_PORTS:
            parser.error("Invalid local port")
    if args.managed_instance and (not args.production or args.preflight_only):
        parser.error("Managed instance requires production server mode")

    if args.production != (args.state_root is not None):
        parser.error("--production and --state-root must be supplied together")
    state_root = ROOT
    if args.production:
        state_root = args.state_root.resolve()
        if not state_root.is_dir() or state_root == ROOT or state_root.is_relative_to(ROOT):
            parser.error("Production state must be an existing directory outside the application tree")
        if not (state_root / ".env").is_file():
            parser.error("Production state is missing .env")
        dist = ROOT / "frontend" / "dist"
        if not (dist / "index.html").is_file() or not (dist / "assets").is_dir():
            parser.error("Compiled React distribution is missing")
        if ROOT.parent.name == "versions":
            if not args.managed_instance and not args.preflight_only:
                parser.error("Installed versions require the managed launcher")
            try:
                verify_installed_state(ROOT, state_root)
            except (OSError, ValueError, KeyError, TypeError):
                parser.error("Installed version or state identity mismatch")
        os.environ["IDM_STATE_ROOT"] = str(state_root)
    elif "IDM_STATE_ROOT" in os.environ:
        parser.error("IDM_STATE_ROOT requires explicit production launch")

    os.chdir(state_root)  # Relative SQLite paths and maintenance state share one stable root.
    try:
        from app.core.config import get_settings
        from app.core.preflight import PreflightError, run_preflight
        settings = get_settings()
        if args.production and settings.api_token.get_secret_value() in {
            "change-this-local-api-token", "change-this-api-token-at-least-12-chars"
        }:
            raise PreflightError("Replace the template API token before production startup.")
        if args.production and (settings.storage_mode == "s3" or
                                (settings.database_url or "").startswith("postgresql")):
            from app.storage.installed_attach import check_existing

            try:
                check_existing(settings)
            except Exception:
                raise PreflightError("Existing storage validation failed; no migration was attempted.") from None
        print("[Preflight] " + run_preflight(
            settings, root=state_root, allow_docker=False if args.no_docker else None,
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
    if args.production:
        def production_app():
            # Recheck installed identity under the lifecycle lock, after preflight.
            if ROOT.parent.name == "versions":
                if not args.managed_instance:
                    raise RuntimeError("Installed versions require the managed launcher")
                verify_installed_state(ROOT, state_root)
            if args.managed_instance:
                from app.main import create_app
                app = create_app(local_origin=f"http://{HOST}:{port}")
            else:
                from app.main import app
            from app.production_web import mount_production_web

            mount_production_web(app, ROOT / "frontend" / "dist")
            if args.managed_instance:
                from app.local_launch import install_local_launch

                install_local_launch(app, state_root, args.managed_instance, port)
            return app

        if args.managed_instance:
            from idm_lifecycle import LifecycleError
            from managed_server import serve_managed

            try:
                return serve_managed(production_app, state_root, ROOT, args.managed_instance, port=port)
            except (LifecycleError, OSError):
                print("[Lifecycle] Cannot acquire backend ownership or bind port", file=sys.stderr)
                return 2
        uvicorn.run(production_app(), host="127.0.0.1", port=8000, reload=False, workers=1)
    else:
        uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True,
                    reload_dirs=[str(ROOT / "backend")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Initialize fresh SQLite or validate an existing provider without writes."""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage", choices=("sqlite", "postgres", "s3"), default="sqlite")
    parser.add_argument("--recover-sqlite", action="store_true")
    parser.add_argument("--web-only", action="store_true")
    args = parser.parse_args()
    if args.recover_sqlite and args.storage != "sqlite":
        parser.error("Recovery is SQLite only")
    state = Path(os.environ["IDM_STATE_ROOT"]).resolve(strict=True)
    if state == ROOT or Path.cwd().resolve() != state:
        raise RuntimeError("Installed smoke must run from the separate state root")
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.config import get_settings
    from app.production_web import mount_production_web
    from fastapi.testclient import TestClient

    settings = get_settings()
    if args.storage == "sqlite":
        if settings.storage_mode != "sql" or settings.database_url != "sqlite:///./data/idm.sqlite3":
            raise RuntimeError("Only fresh installer SQLite profile is allowed")
        database = state / "data" / "idm.sqlite3"
        if args.recover_sqlite:
            from installed_sqlite_backup import check_db
            from app.main import create_app

            check_db(database)
            app = create_app(settings.model_copy(update={"auto_migrate": False}),
                             managed_root=state, job_handlers={})
        else:
            if database.exists():
                raise RuntimeError("Refusing to initialize an existing database")
            from app.main import app

        mount_production_web(app, ROOT / "frontend" / "dist")
        with TestClient(app) as client:
            response = client.get("/api/v1/health/ready")
            if response.status_code != 200 or response.json() != {"status": "ready"}:
                raise RuntimeError("Installed API is not ready")
            if client.get("/").status_code != 200:
                raise RuntimeError("Compiled React index is unavailable")
            if client.get("/api/v1/storage/status").status_code != 401:
                raise RuntimeError("API authentication is not enforced")
    else:
        from app.storage.installed_attach import AttachError, check_existing
        from fastapi import FastAPI

        # Do not enter the real lifespan: repositories may replay journals.
        if (args.storage == "s3") != (settings.storage_mode == "s3"):
            raise RuntimeError("Storage profile mismatch")
        try:
            check_existing(settings)
        except AttachError as exc:
            print("[ATTACH FAIL] " + exc.code, file=sys.stderr, flush=True)
            raise SystemExit(2) from None
        app = FastAPI()
        mount_production_web(app, ROOT / "frontend" / "dist")
        with TestClient(app) as client:
            if client.get("/").status_code != 200:
                raise RuntimeError("Compiled React index is unavailable")
    if args.recover_sqlite:
        check_db(database)
    if not args.web_only:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication
        qt = QApplication([])
        qt.processEvents()
    else:
        from importlib.util import find_spec
        if find_spec("PySide6") is not None:
            raise RuntimeError("Web-only installation unexpectedly contains Qt")
    print("[Installed smoke PASS] " + args.storage + ", React index"
          + ("" if args.web_only else " and Qt"), flush=True)


if __name__ == "__main__":
    main()

"""Validate a candidate on a disposable SQLite copy, never the live database."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-only", action="store_true")
    args = parser.parse_args()
    state = Path(os.environ["IDM_STATE_ROOT"]).resolve(strict=True)
    if state.name != "trial-state" or Path.cwd().resolve() != state:
        raise RuntimeError("Candidate smoke requires isolated trial-state")
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.config import get_settings
    from app.main import create_app
    from app.production_web import mount_production_web
    from fastapi.testclient import TestClient

    settings = get_settings()
    if settings.storage_mode != "sql" or settings.database_url != "sqlite:///./data/idm.sqlite3":
        raise RuntimeError("Candidate must use its isolated SQLite copy")
    settings = settings.model_copy(update={"auto_migrate": False})
    app = create_app(settings, job_handlers={}, managed_root=state)
    mount_production_web(app, ROOT / "frontend" / "dist")
    with TestClient(app) as client:
        if client.get("/api/v1/health/ready").json() != {"status": "ready"}:
            raise RuntimeError("Candidate readiness failed")
        if client.get("/").status_code != 200:
            raise RuntimeError("Candidate React failed")
        response = client.get("/api/v1/storage/status",
                              headers={"Authorization": "Bearer " + settings.api_token.get_secret_value()})
        if response.status_code != 200:
            raise RuntimeError("Candidate authenticated storage status failed")
    if not args.web_only:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication
        qt = QApplication([])
        qt.processEvents()
    else:
        from importlib.util import find_spec
        if find_spec("PySide6") is not None:
            raise RuntimeError("Web-only candidate unexpectedly contains Qt")
    print("[UPGRADE TRIAL PASS]", flush=True)


if __name__ == "__main__":
    main()

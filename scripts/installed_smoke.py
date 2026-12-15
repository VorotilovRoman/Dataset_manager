"""Initialize and check a newly installed local SQLite database without a listening port."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    state = Path(os.environ["IDM_STATE_ROOT"]).resolve(strict=True)
    if state == ROOT or Path.cwd().resolve() != state:
        raise RuntimeError("Installed smoke must run from the separate state root")
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.config import get_settings
    from app.main import app
    from app.production_web import mount_production_web
    from fastapi.testclient import TestClient
    from PySide6.QtWidgets import QApplication

    settings = get_settings()
    if settings.storage_mode != "sql" or settings.database_url != "sqlite:///./data/idm.sqlite3":
        raise RuntimeError("Only the fresh installer SQLite profile is allowed")
    if (state / "data" / "idm.sqlite3").exists():
        raise RuntimeError("Refusing to initialize an existing database")
    mount_production_web(app, ROOT / "frontend" / "dist")
    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")
        if response.status_code != 200 or response.json() != {"status": "ready"}:
            raise RuntimeError("Installed API is not ready")
        if client.get("/").status_code != 200:
            raise RuntimeError("Compiled React index is unavailable")
        if client.get("/api/v1/storage/status").status_code != 401:
            raise RuntimeError("API authentication is not enforced")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    qt = QApplication([])
    qt.processEvents()
    print("[Installed smoke PASS] SQLite, API, React index and Qt", flush=True)


if __name__ == "__main__":
    main()

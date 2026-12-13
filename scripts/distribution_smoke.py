"""Check the extracted distribution using an isolated SQLite database."""
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    sys.path.insert(0, str(ROOT / "backend"))
    os.environ.update(API_TOKEN=secrets.token_hex(24), STORAGE_MODE="sql",
                      AUTO_MIGRATE="true", QT_QPA_PLATFORM="offscreen")
    with tempfile.TemporaryDirectory() as temp:
        os.environ["DATABASE_URL"] = "sqlite:///" + (Path(temp) / "smoke.db").as_posix()
        from fastapi.testclient import TestClient
        from PySide6.QtWidgets import QApplication
        from app.main import app

        with TestClient(app) as client:
            response = client.get("/api/v1/health/ready")
            if response.status_code != 200 or response.json()["status"] != "ready":
                raise RuntimeError("Readiness failure")
            if json.loads((ROOT / "openapi.json").read_bytes()) != json.loads(json.dumps(app.openapi())):
                raise RuntimeError("OpenAPI mismatch")
        qt = QApplication([])
        qt.processEvents()
    print("Distribution readiness, OpenAPI and Qt PASS")


if __name__ == "__main__":
    main()

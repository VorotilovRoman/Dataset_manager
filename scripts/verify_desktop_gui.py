"""Live PySide6 acceptance: Qt button -> ApiClient -> real FastAPI -> selected storage.

Call from the stage-1 Compose matrix; unlike the fake-server GUI unit test, this
checks the actual provider. Credentials come from process environment, not CLI.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def verify(base_url: str, token: str, expected_mode: str, expected_provider: str, timeout: float = 20.0) -> None:
    from frontend_2.app.qt_runtime import configure_font_directory
    configure_font_directory()
    from PySide6.QtWidgets import QApplication
    from frontend_2.app.api.client import ApiClient
    from frontend_2.app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication(["IDM Stage 1 live GUI acceptance"])
    window = MainWindow(show_connect_dialog=False)

    def until(predicate, label: str) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            app.processEvents()
            if predicate():
                return
            if window.storage.error_label.text():
                raise AssertionError(f"Qt {label}: {window.storage.error_label.text()}")
            time.sleep(0.02)
        raise AssertionError(f"Qt {label}: timeout after {timeout}s")

    try:
        window._client = ApiClient(base_url, token)
        window._show_page(1)
        window.refresh_status()
        until(lambda: window.storage.mode.detail_label.text() == expected_provider, "status")
        assert window.storage.mode.value_label.text() == expected_mode.upper(), "wrong Qt storage mode"
        assert window.storage.state.value_label.text() == "Готово", "Qt backend not ready"
        assert window.storage.test_btn.isEnabled(), "Qt self-test button not enabled"
        window.storage.test_btn.click()
        until(lambda: bool(re.search(r"SHA-256:\s*[0-9a-f]{64}", window.storage.result_label.text())),
              "diagnostic POST")
        assert "Чтение и запись работают" in window.storage.result_label.text()
        # This check used the real backend via the same API client as the installed desktop app.
        print(f"PySide6 GUI live PASS: {expected_mode}/{expected_provider} -> GET + button POST + SHA-256", flush=True)
    finally:
        window.close()
        app.processEvents()


def main() -> int:
    base_url = os.getenv("IDM_LIVE_BACKEND_URL", "").strip()
    token = os.getenv("IDM_E2E_TOKEN", "")
    mode = os.getenv("IDM_EXPECTED_MODE", "")
    provider = os.getenv("IDM_EXPECTED_PROVIDER", "")
    if not base_url or not token or not mode or not provider:
        print("Missing IDM_LIVE_BACKEND_URL / IDM_E2E_TOKEN / IDM_EXPECTED_MODE / IDM_EXPECTED_PROVIDER", file=sys.stderr)
        return 2
    try:
        verify(base_url, token, mode, provider)
        return 0
    except Exception as exc:
        print(f"PySide6 GUI live FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

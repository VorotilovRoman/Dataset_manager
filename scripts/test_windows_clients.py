"""Installed React/Qt local authorization and Windows registration smoke."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

from install_windows import install
from installed_dispatch import active_app
from installed_registration import BASE, key_name
from test_windows_zip_distribution import command, assert_removed
from test_windows_distribution import manager, state_of

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from idm_launch_ticket import issue  # noqa: E402
from idm_lifecycle import read_record, backend_busy, runtime_dir  # noqa: E402

QT_CHECK = r"""
import time
from PySide6.QtWidgets import QApplication
from frontend_2.app.local_launch import take_local_ticket, URL
from frontend_2.app.ui.main_window import MainWindow
from frontend_2.app.qt_runtime import configure_font_directory
configure_font_directory()
app = QApplication([])
token = take_local_ticket()
if not token:
    raise RuntimeError("Desktop ticket exchange failed")
window = MainWindow(show_connect_dialog=False)
window.connect_api(URL, token)
deadline = time.monotonic() + 20
while time.monotonic() < deadline:
    app.processEvents()
    if window.connection_btn.text() == "Отключиться":
        break
    time.sleep(0.05)
else:
    raise RuntimeError("Desktop did not connect")
while window._threads and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.05)
if window._threads:
    raise RuntimeError("Desktop requests did not finish")
window.close()
app.processEvents()
print("[PRODUCTION QT PASS]")
"""


def registration(root: Path, version: str | None) -> None:
    import winreg

    key = BASE + "\\" + key_name(root)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            if version is None:
                raise RuntimeError("Uninstall registration still present")
            if (winreg.QueryValueEx(handle, "InstallLocation")[0] != str(root)
                    or winreg.QueryValueEx(handle, "DisplayVersion")[0] != version):
                raise RuntimeError("Windows registration mismatch")
    except FileNotFoundError:
        if version is not None:
            raise RuntimeError("Windows registration missing") from None


def run(archive: Path, commit: str, out: Path, node: Path) -> None:
    if os.name != "nt":
        raise RuntimeError("Windows only")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 8000))
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    root = out / "client-install"
    report = {"commit": commit, "status": "RUNNING", "checks": {}}

    def record(name, status):
        report["checks"][name] = status
        (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(name + ": " + status, flush=True)

    try:
        state = out / "client-state"
        install(archive, root, commit, data_dir=state)
        if state_of(root) != state or (root / "state").exists():
            raise RuntimeError("Separate state identity mismatch")
        record("separate-state-install", "PASS")
        app = active_app(root)
        registration(root, app.name)
        record("registry-install", "PASS")
        command(root, "start_backend.cmd")
        runtime = runtime_dir(state)
        instance = read_record(runtime)
        if not backend_busy(runtime) or not instance or instance["app"] != str(app):
            raise RuntimeError("Backend ownership not confirmed")
        try:
            browser = subprocess.run([str(node), str(ROOT / "frontend/tests/production_launch.mjs")],
                                     cwd=ROOT / "frontend", input=issue(runtime, instance["instance"]),
                                     text=True, timeout=90, check=False)
            record("react-local-launch", "PASS" if browser.returncode == 0 else "FAIL")
        except (OSError, subprocess.TimeoutExpired):
            record("react-local-launch", "FAIL")
        try:
            env = dict(os.environ, IDM_LOCAL_LAUNCH_TICKET=issue(runtime, instance["instance"]),
                       IDM_API_URL="http://127.0.0.1:8000", QT_QPA_PLATFORM="offscreen",
                       IDM_STATE_ROOT=str(state))
            qt = subprocess.run([str(app / ".venv/Scripts/python.exe"), "-c", QT_CHECK],
                                cwd=app, env=env, timeout=60, check=False)
            record("qt-local-launch", "PASS" if qt.returncode == 0 else "FAIL")
        except (OSError, subprocess.TimeoutExpired):
            record("qt-local-launch", "FAIL")
        command(root, "stop.cmd")
        command(root, "uninstall.cmd")
        assert_removed(root)
        if state_of(root) != state or not (state / "data" / "idm.sqlite3").is_file():
            raise RuntimeError("Separate state was not preserved")
        record("separate-state-preserved", "PASS")
        registration(root, None)
        record("registry-uninstall", "PASS")
        if any(status != "PASS" for status in report["checks"].values()):
            raise RuntimeError("One or more client checks failed")
        report["status"] = "PASS"
    except (Exception, KeyboardInterrupt) as exc:
        report["status"] = "FAIL"
        report["error_type"] = type(exc).__name__
        if (root / "installation.json").is_file():
            try:
                manager(root, "stop")
            except Exception:
                pass
        raise
    finally:
        (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--node", type=Path, required=True)
    parser.add_argument("--confirm-disposable", action="store_true", required=True)
    args = parser.parse_args(argv)
    try:
        run(args.archive, args.commit, args.out, args.node)
    except (Exception, KeyboardInterrupt) as exc:
        print("[WINDOWS CLIENTS FAIL] " + type(exc).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

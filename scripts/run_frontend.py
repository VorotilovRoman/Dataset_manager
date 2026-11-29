"""Portable React/Vite launcher for PyCharm Python configurations."""
from __future__ import annotations

import shutil
import socket
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
HOST = "127.0.0.1"
PORT = 5173
URL = f"http://{HOST}:{PORT}"


def port_in_use() -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=0.6):
            return True
    except OSError:
        return False


def _read_local(path: str) -> str:
    """Probe only loopback, without sending API tokens."""
    try:
        with urlopen(f"{URL}{path}", timeout=1.5) as response:
            data = response.read(8193)
        if len(data) > 8192:
            return ""
        return data.decode("utf-8", errors="replace")
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        return ""


def is_dataset_manager_vite() -> bool:
    html = _read_local("/")
    vite = _read_local("/@vite/client")
    return ("<title>Image Dataset Manager</title>" in html
            and "/src/main.tsx" in html
            and "vite" in vite.lower()
            and "import" in vite)


def find_npm() -> str | None:
    return shutil.which("npm.cmd" if sys.platform == "win32" else "npm")


def main() -> int:
    if not (FRONTEND / "package.json").is_file():
        print("[Frontend] Cannot find frontend/package.json", file=sys.stderr)
        return 2
    npm = find_npm()
    if not npm:
        print("[Frontend] npm not found. Install Node.js and reopen PyCharm.", file=sys.stderr)
        return 2

    if port_in_use():
        if is_dataset_manager_vite():
            print(f"[Frontend] Image Dataset Manager Vite is already running at {URL}/")
            print("[Frontend] No second server started. Open the existing URL.")
            return 0
        print(f"[Frontend] Port {PORT} is occupied by another service.", file=sys.stderr)
        print("[Frontend] No process was terminated. Check in PowerShell:", file=sys.stderr)
        print(f"  Get-NetTCPConnection -LocalPort {PORT} -State Listen | Select-Object LocalAddress,OwningProcess", file=sys.stderr)
        print("  Get-Process -Id <OwningProcess>", file=sys.stderr)
        print("[Frontend] Stop the old service intentionally, then retry.", file=sys.stderr)
        return 2

    print(f"[Frontend] Starting React/Vite at {URL}/ (Ctrl+C to stop)", flush=True)
    try:
        return subprocess.run([npm, "run", "dev"], cwd=FRONTEND, check=False).returncode
    except KeyboardInterrupt:
        return 130
    except OSError as exc:
        print(f"[Frontend] Cannot execute npm: {type(exc).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Stable installed launcher: dispatch via the atomically published receipt."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys

from installed_state import resolve_state

VERSION = re.compile(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)|candidate-[a-f0-9]{12}")


def active_app(root: Path) -> Path:
    receipt_path = root / "installation.json"
    if receipt_path.is_symlink():
        raise ValueError("Unsafe installation receipt")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    version = receipt["version"]
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("Invalid installation receipt")
    resolve_state(root, receipt, require_env=False)
    app = root / "versions" / version
    if app.resolve(strict=True) != app:
        raise ValueError("Unsafe version path")
    manifest = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("version") != version or manifest.get("commit") != receipt.get("commit"):
        raise ValueError("Version manifest mismatch")
    return app


def main(argv=None) -> int:
    # The initial dispatch interpreter is retained as long as this install exists.
    root = Path(__file__).resolve().parents[3]
    try:
        app = active_app(root)
        return subprocess.run([str(app / ".venv" / "Scripts" / "python.exe"),
                               str(app / "scripts" / "installed_manager.py"),
                               *(sys.argv[1:] if argv is None else argv)],
                              check=False).returncode
    except (OSError, ValueError, KeyError, TypeError):
        print("[Dispatch] Invalid or unavailable active installation", file=sys.stderr)
        return 2


if __name__ == "__main__":
    result = main()
    if (result and len(sys.argv) > 1 and sys.argv[1] in ("web", "desktop", "both")
            and sys.stdin and sys.stdin.isatty() and sys.stdout.isatty()):
        try:
            input("Launch failed. Press Enter to close...")
        except (EOFError, KeyboardInterrupt):
            pass
    raise SystemExit(result)

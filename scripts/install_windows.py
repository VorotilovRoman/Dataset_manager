"""First-time Windows network installation from a verified distribution ZIP.

This is deliberately not an updater. Existing installation roots are refused.
Python 3.12 x64 and internet access for PyPI are prerequisites.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import struct
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from release_idm import verify, version_name


def archive_identity(archive: Path) -> tuple[str, str]:
    expected = archive.with_suffix(".zip.sha256").read_text(encoding="utf-8").strip()
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if expected != f"{digest}  {archive.name}":
        raise ValueError("Archive checksum mismatch")
    with ZipFile(archive) as package:
        manifest = json.loads(package.read("manifest.json"))
    version = version_name(manifest["version"])
    commit = manifest["commit"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Invalid commit identity")
    return version, commit


def clean_environment(state: Path | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in {"PYTHONPATH", "PYTHONHOME", "IDM_STATE_ROOT", "VIRTUAL_ENV"}}
    env["PYTHONNOUSERSITE"] = "1"
    if state is not None:
        env["IDM_STATE_ROOT"] = str(state)
    return env


def create_state(state: Path) -> None:
    state.mkdir()
    (state / "data").mkdir()
    (state / "config").mkdir()
    # Fresh SQLite only. No inherited or template storage credentials.
    content = ("STORAGE_MODE=sql\nDATABASE_URL=sqlite:///./data/idm.sqlite3\n"
               "AUTO_MIGRATE=true\nLOCAL_DOCKER_AUTOSTART=false\n"
               "LOCAL_DOCKER_AUTOCREATE=false\nAPP_CORS_ORIGINS=http://127.0.0.1:8000\n"
               "API_TOKEN=" + secrets.token_hex(32) + "\n")
    with (state / ".env").open("x", encoding="utf-8") as stream:
        stream.write(content)


def launchers(root: Path, version: str) -> None:
    # Version is validated before being interpolated into CMD source.
    version_name(version)
    prefix = '@echo off\nsetlocal\nset "PYTHONPATH="\nset "PYTHONHOME="\nset "PYTHONNOUSERSITE=1"\n'
    app = f'%~dp0versions\\{version}'
    commands = {"start.cmd": "web", "start_web.cmd": "web",
                "start_desktop.cmd": "desktop", "start_both.cmd": "both",
                "start_backend.cmd": "server", "stop.cmd": "stop", "status.cmd": "status",
                "shortcuts.cmd": "shortcuts"}
    for name, action in commands.items():
        text = prefix + f'"{app}\\.venv\\Scripts\\python.exe" "{app}\\scripts\\installed_manager.py" {action}\nexit /b %errorlevel%\n'
        with (root / name).open("x", encoding="ascii", newline="\r\n") as stream:
            stream.write(text)


def run_step(args: list[str], cwd: Path, env: dict[str, str]) -> None:
    subprocess.run(args, cwd=cwd, env=env, check=True)


def check_platform() -> None:
    if os.name != "nt" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise ValueError("Windows x64 with Python 3.12 x64 is required")


def install(archive: Path, root: Path, expected_commit: str | None = None) -> None:
    check_platform()
    archive = archive.resolve(strict=True)
    if root.is_symlink():
        raise ValueError("Installation root must not be a symbolic link")
    root = root.resolve()
    if root.exists():
        raise ValueError("Choose a new installation directory; updating is not supported yet")
    version, commit = archive_identity(archive)
    if expected_commit is not None and expected_commit != commit:
        raise ValueError("Release commit mismatch")
    # Verify and extract only into a newly created version directory.
    root.mkdir(parents=True, exist_ok=False)
    app = root / "versions" / version
    state = root / "state"
    print("[Install] Verifying distribution", flush=True)
    verify(archive, commit, app, require_notes=False)
    for name in ("backend/app/production_web.py", "scripts/installed_smoke.py",
                 "backend/idm_lifecycle.py", "backend/managed_server.py", "scripts/installed_manager.py",
                 "scripts/installed_shortcuts.py"):
        if not (app / name).is_file():
            raise ValueError("Package does not support permanent installation")
    create_state(state)
    env = clean_environment()
    print("[Install] Installing runtime dependencies", flush=True)
    run_step([sys.executable, "-m", "venv", str(app / ".venv")], app, env)
    python = str(app / ".venv" / "Scripts" / "python.exe")
    run_step([python, "-m", "pip", "--isolated", "install", "pip==26.3.1"], app, env)
    run_step([python, "-m", "pip", "--isolated", "install", "-r",
              str(app / "backend" / "requirements.txt"), "-r",
              str(app / "frontend_2" / "requirements.txt")], app, env)
    run_step([python, "-m", "pip", "check"], app, env)
    print("[Install] Initializing new SQLite and checking application", flush=True)
    run_step([python, str(app / "scripts" / "installed_smoke.py")], state,
             clean_environment(state))
    launchers(root, version)
    with (root / "installation.json").open("x", encoding="utf-8") as stream:
        json.dump({"format": 1, "version": version, "commit": commit,
                   "storage": "sqlite", "state": "state"}, stream, indent=2)
    print(f"[INSTALL PASS] {root}", flush=True)
    print("Run start.cmd (Web), start_desktop.cmd (Qt), start_both.cmd, or stop.cmd.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="Downloaded ZIP with .sha256 sidecar")
    local = os.environ.get("LOCALAPPDATA")
    parser.add_argument("--install-dir", type=Path,
                        default=Path(local) / "DatasetManager" if local else None)
    parser.add_argument("--commit", help="Expected full release SHA (optional)")
    args = parser.parse_args(argv)
    if args.install_dir is None:
        parser.error("--install-dir is required when LOCALAPPDATA is missing")
    try:
        install(args.archive, args.install_dir, args.commit)
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        # Never delete an existing or partially installed directory automatically.
        print(f"[INSTALL FAILED] {type(exc).__name__}; no data deleted. "
              "Inspect the preceding output and choose a fresh target for retry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

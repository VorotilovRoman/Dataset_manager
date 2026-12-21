"""First-time Windows network installation from a verified distribution ZIP.

This is deliberately not an updater. Existing installation roots are refused.
Python 3.12 x64 and internet access for PyPI are prerequisites.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
from pathlib import Path, PureWindowsPath
from zipfile import ZipFile

from release_idm import verify, version_name
from installed_profiles import load_profile, dotenv_line
from installed_permissions import protect_state, safe_acl_failure
from installed_sqlite_backup import atomic_json
from installed_state import OWNER, external_path, owner_document, planned_state
from installed_components import CLIENT_MODES, client_mode, requirement_args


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


# Keep a conservative 149 UTF-16-unit reserve under the legacy 259-character
# file path budget for .venv/PySide6 and future nested wheel files.
MAX_APP_PATH = 110
MAX_FILE_PATH = 259
MAX_DIRECTORY_PATH = 247


class InstallPathError(ValueError):
    """Safe operator-facing diagnosis; never includes a profile or credential."""


def path_units(path: Path) -> int:
    return len(str(path).encode("utf-16-le")) // 2


def check_install_path(root: Path, version: str, archive: Path | None = None) -> Path:
    """Conservative compatibility check; no registry writes or long-path opt-in.

    This is a bounded policy, not a proof that every possible wheel fits.
    Apply before creating either installation or candidate directories.
    """
    version_name(version)
    if root.is_symlink() or root.absolute() != root.resolve():
        raise InstallPathError("Redirected installation path is not supported")
    root = root.resolve()
    if os.name == "nt" and (not root.drive or root.drive.startswith("\\\\")):
        raise InstallPathError("Choose a local drive for installation")
    for part in root.parts[1:]:
        if (part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
                or any(ord(c) < 32 or c in '%!&|<>^"?:*' for c in part)):
            raise InstallPathError("Unsafe installation path component")
    app = root / "versions" / version
    if path_units(app) > MAX_APP_PATH:
        raise InstallPathError(
            f"Installation path too long ({path_units(app)} UTF-16 units, maximum {MAX_APP_PATH} "
            "for the version directory). Choose a short installation root, for example D:/IDM."
        )
    if archive is not None:
        with ZipFile(archive) as package:
            for name in package.namelist():
                # Archive member validity is also checked by release_idm.verify.
                dest = app / name
                if path_units(dest) > MAX_FILE_PATH or path_units(dest.parent) > MAX_DIRECTORY_PATH:
                    raise InstallPathError("Archive member exceeds Windows path budget; choose a shorter installation root")
    return app


def clean_environment(state: Path | None = None) -> dict[str, str]:
    # libpq defaults (notably PGHOSTADDR/PGSERVICE) must never override an
    # installed profile or a newly provisioned loopback database.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("PG")
           and k.upper() not in {"PYTHONPATH", "PYTHONHOME", "IDM_STATE_ROOT", "VIRTUAL_ENV"}}
    env["PYTHONNOUSERSITE"] = "1"
    if state is not None:
        # Installed storage uses only the explicit profile. Keep network/pip
        # configuration for dependency downloads (state=None), not for runtime.
        env = {k: v for k, v in env.items() if not k.upper().startswith("AWS_")
               and k.upper() not in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"}}
        env.update(IDM_STATE_ROOT=str(state), NO_PROXY="127.0.0.1,localhost",
                   AWS_CONFIG_FILE=os.devnull, AWS_SHARED_CREDENTIALS_FILE=os.devnull,
                   AWS_EC2_METADATA_DISABLED="true")
    return env


def create_state(state: Path, profile: dict[str, str] | None = None) -> None:
    state.mkdir(mode=0o700)
    protect_state(state)
    (state / "data" / "runtime").mkdir(parents=True)
    (state / "config").mkdir()
    values = dict(profile if profile is not None else load_profile(None)[1])
    values.update(LOCAL_DOCKER_AUTOSTART="false", LOCAL_DOCKER_AUTOCREATE="false",
                  APP_CORS_ORIGINS="http://127.0.0.1:8000", API_TOKEN=secrets.token_hex(32))
    with (state / ".env").open("x", encoding="utf-8") as stream:
        for key, value in values.items():
            # Keep ordinary values readable; quote only values requiring dotenv escaping.
            if re.fullmatch(r"[A-Za-z0-9_./:@%?&=+-]+", value):
                stream.write(key + "=" + value + "\n")
            else:
                stream.write(dotenv_line(key, value))


def launchers(root: Path, version: str, mode: str = "both") -> None:
    # Version is validated before being interpolated into CMD source.
    version_name(version)
    prefix = '@echo off\nsetlocal\nset "PYTHONPATH="\nset "PYTHONHOME="\nset "PYTHONNOUSERSITE=1"\n'
    app = f'%~dp0versions\\{version}'
    commands = {"start.cmd": "web", "start_web.cmd": "web",
                "start_desktop.cmd": "desktop", "start_both.cmd": "both",
                "start_backend.cmd": "server", "stop.cmd": "stop", "status.cmd": "status",
                "shortcuts.cmd": "shortcuts", "backup.cmd": "backup", "update.cmd": "update",
                "restore_copy.cmd": "restore-copy"}
    if (root / "versions" / version / "scripts" / "installed_canonical.py").is_file():
        commands.update({"storage_check.cmd": "storage-check", "storage_export.cmd": "storage-export",
                         "storage_restore.cmd": "storage-restore", "storage_verify.cmd": "storage-verify"})
    permissions = root / "versions" / version / "scripts" / "installed_permissions.py"
    if permissions.is_file() and "def audit_state(" in permissions.read_text(encoding="utf-8"):
        commands["audit_state.cmd"] = "audit-state"
    maintenance = root / "versions" / version / "scripts" / "installed_maintenance.py"
    if maintenance.is_file() and "def rollback(" in maintenance.read_text(encoding="utf-8"):
        commands["rollback.cmd"] = "rollback"
    if client_mode(mode) == "web":
        del commands["start_desktop.cmd"]
        del commands["start_both.cmd"]
    for name, action in commands.items():
        text = prefix + f'"{app}\\.venv\\Scripts\\python.exe" "{app}\\scripts\\installed_dispatch.py" {action} %*\nexit /b %errorlevel%\n'
        with (root / name).open("x", encoding="ascii", newline="\r\n") as stream:
            stream.write(text)
    # The external cleanup must survive removal of the Python version.
    shutil.copyfile(root / "versions" / version / "scripts" / "uninstall_windows.ps1",
                    root / "uninstall_windows.ps1")
    with (root / "uninstall.cmd").open("x", encoding="ascii", newline="\r\n") as stream:
        stream.write('@echo off\nsetlocal\nset "PYTHONPATH="\nset "PYTHONHOME="\n'
                     'powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0uninstall_windows.ps1"\n'
                     'exit /b %errorlevel%\n')


def run_step(args: list[str], cwd: Path, env: dict[str, str]) -> None:
    subprocess.run(args, cwd=cwd, env=env, check=True)


def check_platform() -> None:
    if os.name != "nt" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise ValueError("Windows x64 with Python 3.12 x64 is required")


class InstallJournal:
    """Structured, credential-free stages. Receipt remains the commit point."""

    def __init__(self, root: Path, version: str, commit: str, mode: str):
        self.path = root / "install-report.json"
        self.doc = {"format": 1, "commit": commit, "version": version,
                    "storage": mode, "status": "RUNNING", "stages": [], "warnings": []}

    @staticmethod
    def now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def __enter__(self):
        self.doc["started_at"] = self.now()
        atomic_json(self.path, self.doc)
        return self

    def stage(self, name: str) -> None:
        stages = self.doc["stages"]
        if stages:
            stages[-1].update(status="PASS", finished_at=self.now())
        stages.append({"name": name, "status": "RUNNING", "started_at": self.now()})
        atomic_json(self.path, self.doc)

    def __exit__(self, exc_type, exc, traceback):
        status = "PASS" if exc is None else "FAIL"
        if self.doc["stages"]:
            self.doc["stages"][-1].update(status=status, finished_at=self.now())
        self.doc.update(status=status, finished_at=self.now())
        if exc is not None:
            self.doc["error_type"] = type(exc).__name__
            if isinstance(exc, subprocess.CalledProcessError):
                self.doc["returncode"] = exc.returncode
        # Do not turn a committed receipt into a failed installation, or mask
        # the original error, if the final report write encounters an I/O error.
        try:
            atomic_json(self.path, self.doc)
        except (OSError, ValueError):
            print("[INSTALL WARNING] Could not finalize install-report.json", file=sys.stderr)
        return False


def managed_selection(mode, registry, port, confirm, profile, recovery, exclusive):
    """Validate the explicit creation branch before touching files or Docker."""
    requested = registry is not None or port is not None or confirm
    if not requested:
        return False
    if (mode not in ("postgres", "s3") or registry is None or type(port) is not int
            or not 1024 <= port <= 65535 or not confirm or profile is not None
            or recovery is not None or exclusive):
        raise ValueError("New managed storage requires mode, registry, port and creation confirmation only")
    return True


def managed_registry_path(root, state, registry):
    # Both code and state can be removed/recovered independently of the registry.
    registry = registry.absolute()
    external_path(root, registry)
    external_path(state, registry)
    # Never store persistent resources in the current source or Setup payload.
    origin = Path(__file__).resolve().parents[1]
    if registry == origin or registry.is_relative_to(origin) or origin.is_relative_to(registry):
        raise ValueError("Managed registry must be outside the source or Setup payload")
    if registry.exists() or registry.is_symlink() or not registry.parent.is_dir():
        raise ValueError("Choose a new managed registry directory with an existing parent")
    return registry


def install(archive: Path, root: Path, expected_commit: str | None = None, *,
            storage_profile: Path | None = None, confirm_exclusive_storage: bool = False,
            bundled_runtime: Path | None = None, wheelhouse: Path | None = None,
            recover_from: Path | None = None, data_dir: Path | None = None,
            clients: str = "both", expected_storage: str = "auto",
            managed_registry: Path | None = None, managed_port: int | None = None,
            confirm_create_managed: bool = False) -> None:
    check_platform()
    clients = client_mode(clients)
    if expected_storage not in ("auto", "sqlite", "postgres", "s3"):
        raise ValueError("Unsupported storage selection")
    if (bundled_runtime is None) != (wheelhouse is None):
        raise ValueError("Offline runtime and wheelhouse must be supplied together")
    if bundled_runtime is not None:
        bundled_runtime = bundled_runtime.resolve(strict=True)
        wheelhouse = wheelhouse.resolve(strict=True)
        if not (bundled_runtime / "python.exe").is_file() or not wheelhouse.is_dir():
            raise ValueError("Incomplete offline runtime")
    create_managed = managed_selection(expected_storage, managed_registry, managed_port,
                                       confirm_create_managed, storage_profile, recover_from,
                                       confirm_exclusive_storage)
    mode, profile = (expected_storage, None) if create_managed else load_profile(storage_profile)
    if expected_storage != "auto" and expected_storage != mode:
        raise ValueError("Selected storage does not match the private profile")
    if recover_from is not None:
        if storage_profile is not None or recover_from.is_symlink():
            raise ValueError("Recovery requires a verified SQLite backup and no storage profile")
        from installed_sqlite_backup import verify_snapshot
        recover_from = recover_from.resolve(strict=True)
        recovery = verify_snapshot(recover_from)
    if mode != "sqlite" and not create_managed and not confirm_exclusive_storage:
        raise ValueError("Existing storage requires explicit exclusive-writer confirmation")
    archive = archive.resolve(strict=True)
    if root.is_symlink() or root.absolute() != root.resolve():
        raise InstallPathError("Installation root must not be a redirected path")
    root = root.resolve()
    if root.exists():
        raise ValueError("Choose a new installation directory; updating is not supported yet")
    version, commit = archive_identity(archive)
    if expected_commit is not None and expected_commit != commit:
        raise ValueError("Release commit mismatch")
    app = check_install_path(root, version, archive)
    try:
        state = planned_state(root, data_dir)
    except ValueError as exc:
        raise InstallPathError(str(exc)) from None
    if create_managed:
        managed_registry = managed_registry_path(root, state, managed_registry)
        with ZipFile(archive) as package:
            if "scripts/managed_provider.py" not in package.namelist():
                raise ValueError("This release does not support managed provisioning")
    separate = state != root / "state"
    if separate:
        # Old packages have no format-2 dispatcher or uninstall implementation.
        with ZipFile(archive) as package:
            if "scripts/installed_state.py" not in package.namelist():
                raise ValueError("This release does not support a separate data directory")
    if clients == "web":
        with ZipFile(archive) as package:
            if "scripts/installed_components.py" not in package.namelist():
                raise ValueError("This release does not support Web-only installation")
    state_id = secrets.token_hex(16) if separate else None
    # Verify and extract only into a newly created version directory.
    root.mkdir(parents=True, exist_ok=False)
    with InstallJournal(root, version, commit, mode) as journal:
        journal.doc["client_mode"] = clients
        journal.stage("verify-distribution")
        print("[Install] Verifying distribution", flush=True)
        verify(archive, commit, app, require_notes=False)
        for name in ("backend/app/production_web.py", "scripts/installed_smoke.py",
                     "backend/idm_lifecycle.py", "backend/managed_server.py", "scripts/installed_manager.py",
                     "scripts/installed_shortcuts.py", "scripts/installed_profiles.py",
                     "backend/app/storage/installed_attach.py", "scripts/installed_permissions.py",
                     "backend/idm_launch_ticket.py", "backend/app/local_launch.py",
                     "scripts/installed_dispatch.py", "scripts/installed_maintenance.py",
                     "scripts/installed_upgrade_smoke.py", "scripts/installed_sqlite_backup.py",
                     "scripts/installed_uninstall.py", "scripts/installed_registration.py", "scripts/uninstall_windows.ps1"):
            if not (app / name).is_file():
                raise ValueError("Package does not support permanent installation")
        if not create_managed:
            journal.stage("create-protected-state")
            create_state(state, profile)
            if separate:
                atomic_json(state / OWNER, owner_document(root, state_id))
        if recover_from is not None:
            journal.stage("restore-verified-snapshot")
            from installed_sqlite_backup import sha256, check_db
            dest = state / "data" / "idm.sqlite3"
            with dest.open("xb") as out, (recover_from / "idm.sqlite3").open("rb") as source:
                shutil.copyfileobj(source, out)
            if sha256(dest) != recovery["files"]["idm.sqlite3"]:
                raise ValueError("Recovery source changed")
            check_db(dest)
            # New API token, no inherited secret or external storage selection.
        env = clean_environment()
        print("[Install] Installing runtime dependencies", flush=True)
        base_python = sys.executable
        pip_options = []
        if bundled_runtime is not None:
            journal.stage("copy-bundled-runtime")
            # venv must reference the permanent base interpreter, never Setup's TEMP.
            permanent = app / "python"
            shutil.copytree(bundled_runtime, permanent)
            base_python = str(permanent / "python.exe")
            pip_options = ["--no-index", "--find-links", str(wheelhouse), "--only-binary=:all:"]
            run_step([base_python, "-I", "-B", "-c",
                      "import sys, struct, ssl, sqlite3, venv; "
                      "assert sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8"], app, env)
        journal.stage("create-venv")
        run_step([base_python, "-m", "venv", str(app / ".venv")], app, env)
        python = str(app / ".venv" / "Scripts" / "python.exe")
        journal.stage("bootstrap-pip")
        run_step([python, "-m", "pip", "--isolated", "install", *pip_options, "pip==26.3.1"], app, env)
        journal.stage("install-dependencies")
        run_step([python, "-m", "pip", "--isolated", "install", *pip_options,
                  *requirement_args(app, clients)], app, env)
        journal.stage("check-dependencies")
        run_step([python, "-m", "pip", "check"], app, env)
        if create_managed:
            journal.stage("provision-managed-storage")
            # The verified installed version has its own permanent Python and dependencies.
            # The bootstrap runtime must not import application dependencies or provision itself.
            run_step([python, str(app / "scripts" / "managed_provider.py"), "create",
                      "--registry", str(managed_registry), "--mode", mode, "--port",
                      str(managed_port), "--confirm-create"], app, env)
            actual, profile = load_profile(managed_registry / "profile.json")
            if actual != mode:
                raise ValueError("New managed profile mode mismatch")
            journal.stage("create-protected-state")
            create_state(state, profile)
            if separate:
                atomic_json(state / OWNER, owner_document(root, state_id))
        journal.stage("installed-smoke")
        print("[Install] Checking selected storage and application", flush=True)
        smoke = [python, str(app / "scripts" / "installed_smoke.py"), "--storage", mode]
        if clients == "web":
            smoke.append("--web-only")
        if recover_from is not None:
            smoke.append("--recover-sqlite")
        run_step(smoke, state, clean_environment(state))
        journal.stage("create-launchers")
        launchers(root, version, clients)
        journal.stage("publish-receipt")
        receipt = root / "installation.json"
        if receipt.exists() or receipt.is_symlink():
            raise ValueError("Unexpected installation receipt")
        doc = {"format": 2 if separate else 1, "version": version, "commit": commit,
               "storage": mode, "state": str(state) if separate else "state", "launcher_version": version,
               "runtime": "bundled" if bundled_runtime else "system", "client_mode": clients}
        if separate:
            doc["state_id"] = state_id
        if create_managed:
            doc["managed_registry"] = str(managed_registry)
        atomic_json(receipt, doc)
        # Registration is optional; the installation remains usable if HKCU is blocked.
        try:
            from installed_registration import register
            register(root, version)
        except (OSError, ValueError, KeyError):
            journal.doc["warnings"].append("windows-registration-failed")
            print("[INSTALL WARNING] Windows Apps registration failed; use uninstall.cmd", file=sys.stderr)
        print(f"[INSTALL PASS] {root}", flush=True)
        if clients == "both":
            print("Run start.cmd (Web), start_desktop.cmd (Qt), start_both.cmd, or stop.cmd.")
        else:
            print("Run start.cmd (Web) or stop.cmd.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="Downloaded ZIP with .sha256 sidecar")
    local = os.environ.get("LOCALAPPDATA")
    parser.add_argument("--install-dir", type=Path,
                        default=Path(local) / "DatasetManager" if local else None)
    parser.add_argument("--data-dir", type=Path, help="Optional new separate directory for persistent state")
    parser.add_argument("--commit", help="Expected full release SHA (optional)")
    parser.add_argument("--storage-profile", type=Path, help="Private JSON for initialized PostgreSQL or S3")
    parser.add_argument("--storage-mode", choices=("auto", "sqlite", "postgres", "s3"), default="auto")
    parser.add_argument("--managed-registry", type=Path)
    parser.add_argument("--managed-port", type=int)
    parser.add_argument("--confirm-create-managed", action="store_true")
    parser.add_argument("--clients", choices=CLIENT_MODES, default="both")
    parser.add_argument("--confirm-exclusive-storage", action="store_true",
                        help="Confirm all other writers stopped; normal startup may recover journals")
    parser.add_argument("--recover-from", type=Path, help="Verified SQLite backup directory for a new installation")
    args = parser.parse_args(argv)
    if args.install_dir is None:
        parser.error("--install-dir is required when LOCALAPPDATA is missing")
    try:
        install(args.archive, args.install_dir, args.commit, storage_profile=args.storage_profile,
                confirm_exclusive_storage=args.confirm_exclusive_storage, recover_from=args.recover_from,
                data_dir=args.data_dir, clients=args.clients, expected_storage=args.storage_mode,
                managed_registry=args.managed_registry, managed_port=args.managed_port,
                confirm_create_managed=args.confirm_create_managed)
        return 0
    except InstallPathError as exc:
        print('[INSTALL FAILED] ' + str(exc), file=sys.stderr)
        return 1
    except (Exception, KeyboardInterrupt) as exc:
        # Never delete an existing or partially installed directory automatically.
        print(f"[INSTALL FAILED] {safe_acl_failure(exc) or type(exc).__name__}; no data deleted. "
              "Inspect the preceding output and choose a fresh target for retry.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

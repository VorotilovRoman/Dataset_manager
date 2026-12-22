"""Offline local SQLite backup and same-schema application upgrade.

Caller holds the installed command lock. Rollback is receipt-only and
requires unchanged SQLite data/configuration. No live schema migration or
external provider mutation is supported by this increment.
"""
from __future__ import annotations

import errno
import json
import re
from pathlib import Path
import secrets
import shutil
import sys
from tempfile import TemporaryDirectory

from install_windows import InstallPathError, archive_identity, check_install_path, clean_environment, run_step
from release_idm import validate, verify, version_name
from installed_sqlite_backup import SCHEMA, atomic_json, check_db, sha256, snapshot, verify_snapshot
from installed_permissions import protect_state
from installed_state import resolve_state
from installed_components import receipt_client_mode, requirement_args
from idm_lifecycle import MANAGED_PORTS, exclusive, bind_listener, read_record, LifecycleError


def checked_receipt(app: Path) -> dict:
    root = app.parents[1]
    path = root / "installation.json"
    if path.is_symlink():
        raise LifecycleError("Unsafe receipt")
    receipt = json.loads(path.read_text(encoding="utf-8"))
    manifest = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
    if (receipt.get("version") != app.name or receipt.get("commit") != manifest.get("commit")
            or receipt.get("storage") != "sqlite" or manifest.get("schema") != SCHEMA):
        raise LifecycleError("Only the active SQLite installation at the current schema is supported")
    resolve_state(root, receipt)
    receipt_client_mode(receipt)
    anchor = version_name(receipt.get("launcher_version", ""))
    if not (root / "versions" / anchor / "scripts" / "installed_dispatch.py").is_file():
        raise LifecycleError("This installation predates the stable launcher")
    return receipt


def sqlite_source(state: Path, runtime: Path) -> Path:
    from dotenv import dotenv_values

    env = state / ".env"
    cutover = runtime / "storage-cutover.json"
    if env.is_symlink() or not env.is_file() or cutover.exists() or cutover.is_symlink():
        raise LifecycleError("Storage cutover or redirected configuration requires manual maintenance")
    values = dotenv_values(env, interpolate=False)
    # Pydantic reads keys case-insensitively. Refuse ambiguity and interpolation.
    if len({key.casefold() for key in values}) != len(values) or "${" in env.read_text(encoding="utf-8"):
        raise LifecycleError("Ambiguous or interpolated configuration")
    values = {key.upper(): value for key, value in values.items()}
    if (values.get("STORAGE_MODE") != "sql"
            or values.get("DATABASE_URL") != "sqlite:///./data/idm.sqlite3"):
        raise LifecycleError("Only the standard installed SQLite path is supported")
    database = state / "data" / "idm.sqlite3"
    check_db(database)
    return database


def make_backup(app: Path, state: Path, runtime: Path) -> Path:
    receipt = checked_receipt(app)
    if resolve_state(app.parents[1], receipt) != state:
        raise LifecycleError("Installation state mismatch")
    database = sqlite_source(state, runtime)
    parent = state / "backups"
    if not parent.exists() and not parent.is_symlink():
        parent.mkdir(mode=0o700)
        protect_state(parent)
    if not parent.is_dir() or parent.resolve(strict=True) != parent:
        raise LifecycleError("Unsafe backup directory")
    dest = parent / ("snapshot-" + secrets.token_hex(16))
    dest.mkdir(mode=0o700)
    protect_state(dest)
    snapshot(database, dest / "idm.sqlite3")
    shutil.copyfile(state / ".env", dest / "configuration.env")
    if sha256(dest / "configuration.env") != sha256(state / ".env"):
        raise LifecycleError("Configuration changed during backup")
    atomic_json(dest / "backup.json", {
        "format": 1, "schema": SCHEMA, "version": receipt["version"], "commit": receipt["commit"],
        "files": {name: sha256(dest / name) for name in ("idm.sqlite3", "configuration.env")},
    })
    verify_snapshot(dest)
    return dest


def restore_copy(source: Path, destination: Path) -> Path:
    """Extract a verified recovery copy only; never replace an active installation."""
    if source.is_symlink() or destination.is_symlink():
        raise LifecycleError("Redirected recovery path")
    source = source.resolve(strict=True)
    destination = destination.resolve()
    doc = verify_snapshot(source)
    if destination.exists():
        raise LifecycleError("Recovery destination must be new")
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    protect_state(destination)
    for name, expected in doc["files"].items():
        target = destination / name
        with target.open("xb") as out, (source / name).open("rb") as inp:
            shutil.copyfileobj(inp, out)
        if sha256(target) != expected:
            raise LifecycleError("Backup changed during recovery copy")
    atomic_json(destination / "backup.json", doc)
    verify_snapshot(destination)
    return destination


def same_migrations(old: Path, new: Path) -> None:
    def inventory(app):
        manifest = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
        entries = {name: digest for name, digest in manifest["files"].items()
                   if name.startswith("backend/migrations/") or name == "backend/alembic.ini"}
        if not entries:
            raise LifecycleError("Migration inventory missing")
        for name, digest in entries.items():
            path = app / name
            if path.resolve(strict=True) != path or sha256(path) != digest:
                raise LifecycleError("Migration files do not match release manifest")
        return entries
    if inventory(old) != inventory(new):
        raise LifecycleError("Migration change requires explicit migration and recovery plan")


def offline_wheel_args(bundle: Path, archive: Path, expected_commit: str, manifest_sha: str) -> list[str]:
    from setup_bundle import MANIFEST, verify_bundle

    if bundle.absolute() != bundle.resolve(strict=True):
        raise LifecycleError("Unsafe offline bundle path")
    if not isinstance(manifest_sha, str) or not re.fullmatch(r"[a-f0-9]{64}", manifest_sha):
        raise LifecycleError("Expected trusted offline bundle manifest SHA-256")
    if sha256(bundle / MANIFEST) != manifest_sha:
        raise LifecycleError("Offline bundle manifest digest mismatch")
    doc = verify_bundle(bundle)
    if sha256(bundle / MANIFEST) != manifest_sha:
        raise LifecycleError("Offline bundle manifest changed")
    embedded = bundle / "release" / doc["archive"]
    if doc["commit"] != expected_commit or sha256(embedded) != sha256(archive):
        raise LifecycleError("Offline bundle does not match candidate archive")
    return ["--no-index", "--find-links", str(bundle.resolve() / "wheels"), "--only-binary=:all:"]


def prepare_candidate(app: Path, archive: Path, expected_commit: str, receipt: dict,
                      *, offline_bundle: Path | None = None, offline_bundle_sha256: str | None = None) -> tuple[Path, dict]:
    version, commit = archive_identity(archive)
    if (offline_bundle is None) != (offline_bundle_sha256 is None):
        raise LifecycleError("Offline bundle and trusted manifest SHA-256 must be supplied together")
    pip_options = offline_wheel_args(offline_bundle, archive, expected_commit, offline_bundle_sha256) if offline_bundle else []
    if commit != expected_commit or commit == receipt["commit"] or version == app.name:
        raise LifecycleError("Candidate must have a new version and the expected commit")
    try:
        candidate = check_install_path(app.parents[1], version, archive)
    except InstallPathError as exc:
        raise LifecycleError(str(exc)) from None
    if candidate.exists():
        raise LifecycleError("Candidate directory already exists; use a new version or inspect the retained candidate")
    verify(archive, commit, candidate, require_notes=False)
    manifest = json.loads((candidate / "manifest.json").read_text(encoding="utf-8"))
    if manifest["schema"] != SCHEMA:
        raise LifecycleError("Live schema migrations are not supported")
    for name in ("scripts/installed_manager.py", "scripts/installed_dispatch.py",
                 "scripts/installed_maintenance.py", "scripts/installed_upgrade_smoke.py",
                 "scripts/installed_uninstall.py", "scripts/installed_registration.py"):
        if not (candidate / name).is_file():
            raise LifecycleError("Candidate does not support installed upgrades")
    if receipt.get("format") == 2 and not (candidate / "scripts" / "installed_state.py").is_file():
        raise LifecycleError("Candidate does not support separate installation state")
    clients = receipt_client_mode(receipt)
    if clients == "web" and not (candidate / "scripts" / "installed_components.py").is_file():
        raise LifecycleError("Candidate does not support Web-only installation")
    same_migrations(app, candidate)
    env = clean_environment()
    # Bundled installations retain their original permanent base interpreter.
    # Do not bind the new venv to a temporary extracted Python.
    if receipt.get("runtime") == "bundled":
        anchor = app.parent / version_name(receipt["launcher_version"]) / "python"
        python = str(anchor / "python.exe")
    elif receipt.get("runtime") == "system":
        python = sys._base_executable
    else:
        raise LifecycleError("Unknown runtime type")
    run_step([python, "-m", "venv", str(candidate / ".venv")], candidate, env)
    exe = str(candidate / ".venv" / "Scripts" / "python.exe")
    run_step([exe, "-m", "pip", "--isolated", "install", *pip_options, "pip==26.3.1"], candidate, env)
    run_step([exe, "-m", "pip", "--isolated", "install", *pip_options,
              *requirement_args(candidate, clients)], candidate, env)
    run_step([exe, "-m", "pip", "check"], candidate, env)
    return candidate, dict(receipt, version=version, commit=commit)


def upgrade(app: Path, state: Path, runtime: Path, archive: Path, commit: str,
            *, offline_bundle: Path | None = None, offline_bundle_sha256: str | None = None) -> Path:
    receipt = checked_receipt(app)
    if resolve_state(app.parents[1], receipt) != state:
        raise LifecycleError("Installation state mismatch")
    if (state / ".env").is_symlink():
        raise LifecycleError("Unsafe state configuration")
    before = sha256(state / ".env")
    # Validate the live database read-only before preparing the candidate.
    # The backend and maintenance locks remain held throughout. A path or
    # dependency failure must not create a backup or mutate live state.
    sqlite_source(state, runtime)
    candidate, new_receipt = prepare_candidate(app, archive, commit, receipt, offline_bundle=offline_bundle,
                                               offline_bundle_sha256=offline_bundle_sha256)
    backup = make_backup(app, state, runtime)
    trial = backup / "trial-state"
    trial.mkdir(mode=0o700)
    protect_state(trial)
    (trial / "data").mkdir()
    shutil.copyfile(backup / "configuration.env", trial / ".env")
    snapshot(backup / "idm.sqlite3", trial / "data" / "idm.sqlite3")
    exe = str(candidate / ".venv" / "Scripts" / "python.exe")
    smoke = [exe, str(candidate / "scripts" / "installed_upgrade_smoke.py")]
    if receipt_client_mode(receipt) == "web":
        smoke.append("--web-only")
    run_step(smoke, trial, clean_environment(trial))
    check_db(trial / "data" / "idm.sqlite3")
    if checked_receipt(app) != receipt or sha256(state / ".env") != before:
        raise LifecycleError("Installation changed during validation")
    sqlite_source(state, runtime)
    verify_snapshot(backup)
    # Sole commit point. The live database and configuration are untouched.
    atomic_json(app.parents[1] / "installation.json", new_receipt)
    return backup


def snapshot_fingerprint(path: Path, runtime: Path) -> str:
    """Bounded-memory, conservative standalone SQLite backup identity.

    Even physical differences without logical data loss can refuse rollback.
    TemporaryDirectory owns only a new private scratch path.
    """
    if runtime.resolve(strict=True) != runtime:
        raise LifecycleError("Unsafe rollback scratch directory")
    with TemporaryDirectory(prefix="rollback-check-", dir=runtime) as folder:
        copy = Path(folder) / "check.sqlite3"
        snapshot(path, copy)
        return sha256(copy)


def retained_version(root: Path, version: str, commit: str) -> Path:
    candidate = root / "versions" / version_name(version)
    if candidate.resolve(strict=True) != candidate:
        raise LifecycleError("Unsafe retained version path")
    path = candidate / "manifest.json"
    if path.resolve(strict=True) != path:
        raise LifecycleError("Unsafe retained manifest")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if (doc.get("version") != version or doc.get("commit") != commit
            or doc.get("schema") != SCHEMA or not isinstance(doc.get("files"), dict)):
        raise LifecycleError("Retained version identity mismatch")
    from release_idm import REQUIRED
    if not REQUIRED <= doc["files"].keys():
        raise LifecycleError("Retained version inventory incomplete")
    seen = set()
    for name, expected in doc["files"].items():
        validate(name, b"")
        if name.casefold() in seen:
            raise LifecycleError("Retained version inventory collision")
        seen.add(name.casefold())
        entry = candidate / name
        if (not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected)
                or entry.resolve(strict=True) != entry or sha256(entry) != expected):
            raise LifecycleError("Retained release file hash mismatch")
    if not (candidate / ".venv" / "Scripts" / "python.exe").is_file():
        raise LifecycleError("Retained version has no permanent environment")
    return candidate


def rollback(app: Path, state: Path, runtime: Path, backup: Path, commit: str, *,
             confirm=False) -> Path:
    """Never rewind the live database. Refuse if anything changed since backup."""
    if not confirm or not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise LifecycleError("Rollback requires explicit confirmation and expected full target commit")
    receipt = checked_receipt(app)
    root = app.parents[1]
    if resolve_state(root, receipt) != state or commit == receipt["commit"]:
        raise LifecycleError("Rollback identity mismatch")
    if (backup.absolute() != backup.resolve(strict=True) or backup.parent != state / "backups"
            or not re.fullmatch(r"snapshot-[a-f0-9]{32}", backup.name)):
        raise LifecycleError("Use a verified local pre-upgrade snapshot")
    doc = verify_snapshot(backup)
    if doc["commit"] != commit or doc["version"] == app.name:
        raise LifecycleError("Rollback snapshot does not match target commit")
    previous = retained_version(root, doc["version"], commit)
    same_migrations(app, previous)
    if receipt.get("format") == 2 and not (previous / "scripts" / "installed_state.py").is_file():
        raise LifecycleError("Retained version cannot use separate state")
    clients = receipt_client_mode(receipt)
    if clients == "web" and not (previous / "scripts" / "installed_components.py").is_file():
        raise LifecycleError("Retained version cannot use Web-only mode")
    sqlite_source(state, runtime)
    expected_snapshot = doc["files"]["idm.sqlite3"]
    expected_env = doc["files"]["configuration.env"]

    def unchanged():
        if (checked_receipt(app) != receipt or verify_snapshot(backup) != doc
                or sha256(state / ".env") != expected_env
                or snapshot_fingerprint(sqlite_source(state, runtime), runtime) != expected_snapshot):
            raise LifecycleError("Live data or configuration changed; rollback refused without rewinding data")

    unchanged()
    # Preserve a fresh recovery point and trial the old code on a disposable copy.
    recovery = make_backup(app, state, runtime)
    if sha256(recovery / "idm.sqlite3") != expected_snapshot:
        raise LifecycleError("Live snapshot changed; rollback refused without rewinding data")
    trial = recovery / "trial-state"
    trial.mkdir(mode=0o700)
    protect_state(trial)
    (trial / "data").mkdir()
    shutil.copyfile(recovery / "configuration.env", trial / ".env")
    snapshot(recovery / "idm.sqlite3", trial / "data" / "idm.sqlite3")
    exe = str(previous / ".venv" / "Scripts" / "python.exe")
    smoke = [exe, str(previous / "scripts" / "installed_upgrade_smoke.py")]
    if clients == "web":
        smoke.append("--web-only")
    run_step(smoke, trial, clean_environment(trial))
    check_db(trial / "data" / "idm.sqlite3")
    unchanged()
    verify_snapshot(recovery)
    retained_version(root, doc["version"], commit)
    # Only the receipt changes. Preserve data, configuration and both versions.
    atomic_json(root / "installation.json", dict(receipt, version=previous.name, commit=commit))
    return recovery


def maintenance_listener(runtime: Path):
    """Called only under both state locks. Never contact or stop the listener."""
    for port in MANAGED_PORTS:
        try:
            return bind_listener(port)
        except OSError as exc:
            if exc.errno not in (errno.EADDRINUSE, errno.EACCES) and getattr(exc, "winerror", None) not in (10013, 10048):
                raise
            if read_record(runtime) is not None:
                raise LifecycleError("Unresolved backend record. Start and stop the managed backend first.") from exc
    raise LifecycleError("No local port available for maintenance (8000-8010)")


def perform(app: Path, state: Path, runtime: Path, action: str,
            archive: Path | None = None, commit: str | None = None,
            *, offline_bundle: Path | None = None, offline_bundle_sha256: str | None = None,
            rollback_backup: Path | None = None, confirm_rollback: bool = False) -> Path:
    # Hold both gates throughout: installed backend and ordinary maintenance
    # use different locks, and both must be excluded.
    with exclusive(runtime / "installed-backend.lock"):
        with exclusive(runtime / "storage-maintenance.lock"):
            with maintenance_listener(runtime):
                if action == "backup":
                    return make_backup(app, state, runtime)
                if action == "update" and archive is not None and commit is not None:
                    return upgrade(app, state, runtime, archive.resolve(strict=True), commit,
                                   offline_bundle=offline_bundle, offline_bundle_sha256=offline_bundle_sha256)
                if action == "rollback" and rollback_backup is not None and commit is not None:
                    return rollback(app, state, runtime, rollback_backup.absolute(), commit, confirm=confirm_rollback)
                raise LifecycleError("Maintenance action requires explicit inputs")

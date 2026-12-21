"""Canonical operations for an installed controller. No implicit activation."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from installed_permissions import protect_state
from installed_profiles import load_profile
from installed_state import resolve_state
from installed_sqlite_backup import check_db

ROOT = Path(__file__).resolve().parents[1]
ACTIONS = ("storage-check", "storage-export", "storage-restore", "storage-verify")


def ordinary(path: Path, *, existing=True) -> Path:
    path = path.absolute()
    if path.resolve(strict=existing) != path or path.is_symlink():
        raise ValueError("Redirected maintenance path")
    return path


def command_args(args) -> list[str]:
    action = args.action
    if action not in ACTIONS:
        raise ValueError("Unsupported canonical action")
    if getattr(args, "archive", None) or getattr(args, "commit", None) or getattr(args, "restore_dir", None):
        raise ValueError("Unrelated maintenance flags")
    if action != "storage-verify" and not args.offline_confirmed:
        raise ValueError("Explicit --offline-confirmed is required; stop all other storage writers")
    if bool(args.output) != (action == "storage-export"):
        raise ValueError("Export requires --output only")
    if bool(args.backup) != (action in ("storage-restore", "storage-verify")):
        raise ValueError("Restore/verify requires --backup")
    if action == "storage-restore":
        if bool(args.target_profile) == bool(args.target_sqlite):
            raise ValueError("Choose exactly one separate restore target")
    elif args.target_profile or args.target_sqlite or args.dry_run or args.resume:
        raise ValueError("Target and restore options require storage-restore")
    command = [action]
    for field, flag in (("output", "--output"), ("backup", "--backup"),
                        ("target_profile", "--target-profile"), ("target_sqlite", "--target-sqlite")):
        path = getattr(args, field)
        if path is not None:
            command += [flag, str(ordinary(path, existing=field != "output"))]
    for field, flag in (("offline_confirmed", "--offline-confirmed"),
                        ("dry_run", "--dry-run"), ("resume", "--resume")):
        if getattr(args, field):
            command.append(flag)
    return command


def separate_output(output: Path, root: Path, state: Path) -> Path:
    output = ordinary(output, existing=False)
    for protected in (root, state):
        if output == protected or output.is_relative_to(protected) or protected.is_relative_to(output):
            raise ValueError("Choose an output outside application and state directories")
    if output.exists() or not output.parent.is_dir():
        raise ValueError("Choose a new output directory with an existing parent")
    return output


def source_identity(state):
    root = ROOT.parents[1]
    receipt = root / "installation.json"
    if receipt.resolve(strict=True) != receipt:
        raise ValueError("Redirected receipt")
    doc = json.loads(receipt.read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    if (doc["version"] != ROOT.name or doc["commit"] != manifest["commit"]
            or manifest["version"] != ROOT.name or resolve_state(root, doc) != state):
        raise ValueError("Installation identity mismatch")
    cutover = state / "data" / "runtime" / "storage-cutover.json"
    if cutover.exists() or cutover.is_symlink():
        raise ValueError("Cutover state requires administrative maintenance workflow")
    return root, doc


def source_settings(state, doc):
    from app.core.config import get_settings
    from app.storage.installed_attach import check_existing
    from dotenv import dotenv_values

    env = state / ".env"
    values = dotenv_values(env, interpolate=False)
    if len({key.casefold() for key in values}) != len(values) or "${" in env.read_text(encoding="utf-8"):
        raise ValueError("Ambiguous or interpolated storage configuration")
    settings = get_settings()
    mode = doc["storage"]
    if mode == "sqlite":
        if settings.storage_mode != "sql" or settings.database_url != "sqlite:///./data/idm.sqlite3":
            raise ValueError("SQLite identity mismatch")
        check_db(state / "data" / "idm.sqlite3")
    elif mode == "postgres":
        if settings.storage_mode != "sql" or not (settings.database_url or "").startswith("postgresql+psycopg://"):
            raise ValueError("PostgreSQL identity mismatch")
        check_existing(settings)
    elif mode == "s3":
        if settings.storage_mode != "s3":
            raise ValueError("S3 identity mismatch")
        check_existing(settings)
    else:
        raise ValueError("Unsupported installed storage")
    return settings.model_copy(update={"auto_migrate": False, "s3_allow_initialize": False,
                                       "local_docker_autostart": False, "local_docker_autocreate": False})


def target_settings(args):
    from app.core.config import Settings
    from app.storage.installed_attach import check_existing

    if args.target_sqlite:
        database = ordinary(args.target_sqlite)
        check_db(database)
        from sqlalchemy.engine import URL
        url = URL.create("sqlite", database=str(database)).render_as_string(hide_password=False)
        mode, fields = "sqlite", {"database_url": url, "storage_mode": "sql"}
    else:
        mode, profile = load_profile(ordinary(args.target_profile))
        fields = {k.lower(): v for k, v in profile.items()
                  if k not in {"AUTO_MIGRATE", "S3_ALLOW_INITIALIZE"}}
    target = Settings(_env_file=None, **fields, api_token="canonical-offline-not-served",
                      auto_migrate=False, s3_allow_initialize=False,
                      local_docker_autostart=False, local_docker_autocreate=False)
    if mode == "postgres":
        check_existing(target)
    # S3 requires an existing bucket and empty prefix, not initialized schema.
    return target


def run(args):
    from app.storage.canonical_backup import verify_backup
    from app.storage.canonical_restore import distinct, restore_backup
    from app.storage.factory import make_storage_backend
    from app.storage.maintenance import export_backup, integrity
    from app.storage.maintenance_lock import exclusive

    command_args(args)
    if args.action == "storage-verify":
        doc = verify_backup(args.backup)
        return {"status": "pass", "graph_sha256": doc["graph_sha256"], "counts": doc["counts"]}
    state = ordinary(Path(os.environ["IDM_STATE_ROOT"]))
    if Path.cwd().resolve() != state:
        raise ValueError("Maintenance requires the installed state working directory")
    with exclusive(state):
        root, doc = source_identity(state)
        settings = source_settings(state, doc)
        source = make_storage_backend(settings)
        try:
            if args.action == "storage-check":
                report = integrity(source)
                return {k: report[k] for k in ("status", "source_sha256", "record_counts", "issue_counts")}
            if args.action == "storage-export":
                output = separate_output(args.output, root, state)
                output.mkdir(mode=0o700, exist_ok=False)
                protect_state(output)
                manifest, _ = export_backup(source, output / "package", offline_confirmed=True)
                return {"status": "pass", "graph_sha256": manifest["graph_sha256"],
                        "counts": manifest["counts"], "package": str(output / "package")}
            target = make_storage_backend(target_settings(args))
            try:
                distinct(source, target)
                return restore_backup(target, args.backup, offline_confirmed=True,
                                      dry_run=args.dry_run, resume=args.resume)
            finally:
                target.close()
        finally:
            source.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=ACTIONS)
    for field in ("output", "backup", "target-profile", "target-sqlite"):
        parser.add_argument("--" + field, type=Path)
    for field in ("offline-confirmed", "dry-run", "resume"):
        parser.add_argument("--" + field, action="store_true")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT / "backend"))
    from app.storage.canonical_backup import BackupError
    from app.storage.installed_attach import AttachError

    try:
        result = run(args)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True), flush=True)
        return 0 if result["status"] == "pass" else 1
    except (BackupError, AttachError) as exc:
        print(json.dumps({"status": "fail", "code": exc.code}), flush=True)
        return 1
    except (Exception, KeyboardInterrupt):
        print(json.dumps({"status": "fail", "code": "INSTALLED_MAINTENANCE_UNAVAILABLE"}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

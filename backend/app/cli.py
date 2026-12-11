"""Infrastructure diagnostics and safe Stage 2 catalog seed utilities."""
import argparse
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.services.storage_diagnostics import run_storage_self_test
from app.storage.factory import make_storage_backend


def _seed(args: argparse.Namespace) -> int:
    from app.services.seed_service import apply_seed, plan_seed

    settings = get_settings()
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", args.namespace):
        raise ValueError("namespace must start with a lowercase ASCII letter (max 32 characters)")
    if not 1 <= args.projects <= 1000:
        raise ValueError("projects must be in range 1..1000")
    if settings.storage_mode == "sql":
        url = make_url(settings.database_url)
        # Connecting to a missing SQLite path creates a file even on SELECT.
        if url.get_backend_name() == "sqlite" and url.database not in (None, ":memory:"):
            if not Path(url.database).expanduser().is_file():
                raise ValueError("SQLite file does not exist; initialize storage separately")
    backend = make_storage_backend(settings)
    try:
        # Deliberately DO NOT call initialize(): it may create a bucket, upgrade
        # migrations, or write schema metadata during an allegedly read-only run.
        backend.check_ready()
        provider = backend.status().provider
        if args.apply and args.confirm_provider != provider:
            raise ValueError(
                f"Target provider is {provider!r}; pass --confirm-provider {provider}"
            )
        if settings.storage_mode == "sql":
            from sqlalchemy import text
            from app.storage.sql.catalog_repository import SQLCatalogRepository

            with backend.engine.connect() as connection:
                version = connection.execute(
                    text("SELECT version_num FROM schema_migrations")
                ).scalar_one()
            # Known additive catalog/job/history migrations preserve seed compatibility.
            # Keep an explicit allowlist: unknown/new revisions still fail closed.
            if version not in (
                "0002_stage2_catalog", "0003_asset_search", "0004_annotation_revisions",
                "0005_dataset_catalog", "0006_dataset_split", "0007_dataset_publication", "0008_durable_jobs", "0009_job_blobs",
                "0010_history_compat",
            ):
                raise ValueError(f"Unsupported catalog migration revision: {version}")
            repo = SQLCatalogRepository(backend.engine)
        else:
            from app.storage.s3.catalog_repository import S3CatalogRepository

            repo = S3CatalogRepository(backend)
            # A pending journal must not be recovered by --dry-run.
            if not args.apply and repo._keys("system/catalog/transactions/"):
                raise RuntimeError("Pending S3 journal; dry-run cannot recover or change storage")
            repo.initialize()
        plan = plan_seed(repo, args.namespace, args.projects)
        report = plan.report(provider, "apply" if args.apply else "dry-run")
        if plan.conflicts:
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 2
        if args.apply:
            report["created"] = apply_seed(repo, plan)
            report["status"] = "applied"
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    finally:
        backend.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Image Dataset Manager utilities")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("self-test")
    activate = commands.add_parser("activate-empty-dataset-v2", help="Offline, empty S3 dataset namespace only")
    activate.add_argument("--offline", action="store_true", required=True,
                          help="Confirm all other writers are stopped")
    activate.add_argument("--confirm-bucket", required=True)
    activate.add_argument("--confirm-prefix", required=True)
    plan_upgrade = commands.add_parser("plan-dataset-v2-upgrade", help="Read-only offline legacy S3 preflight")
    plan_upgrade.add_argument("--offline", action="store_true", required=True)
    plan_upgrade.add_argument("--confirm-bucket", required=True)
    plan_upgrade.add_argument("--confirm-prefix", required=True)
    for name in ("backup-dataset-v1", "stage-dataset-v2-upgrade",
                 "activate-dataset-v2-upgrade", "rollback-dataset-v2-upgrade"):
        upgrade = commands.add_parser(name, help="Offline legacy migration maintenance; exact backup required for staging/cutover")
        upgrade.add_argument("--offline", action="store_true", required=True)
        upgrade.add_argument("--confirm-bucket", required=True)
        upgrade.add_argument("--confirm-prefix", required=True)
        upgrade.add_argument("--backup-dir", required=True)
    seed = commands.add_parser("seed", help="Preview or explicitly apply demo catalog data")
    seed.add_argument("--namespace", required=True)
    seed.add_argument("--projects", type=int, default=10)
    action = seed.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="Read-only preview (default)")
    action.add_argument("--apply", action="store_true", help="Write missing demo records")
    seed.add_argument("--confirm-provider", choices=["sqlite", "postgresql", "s3-compatible"],
                      help="Required with --apply; match the active provider")
    args = parser.parse_args()

    try:
        if args.command == "seed":
            return _seed(args)
        if args.command in ("activate-empty-dataset-v2", "plan-dataset-v2-upgrade",
                            "backup-dataset-v1", "stage-dataset-v2-upgrade",
                            "activate-dataset-v2-upgrade", "rollback-dataset-v2-upgrade"):
            from app.storage.s3.dataset_layout import activate_empty
            from app.storage.s3.dataset_upgrade import plan_legacy_upgrade
            settings = get_settings()
            if settings.storage_mode != "s3" or settings.s3_bucket != args.confirm_bucket or settings.s3_prefix.strip("/") != args.confirm_prefix:
                raise ValueError("Confirm exact active S3 bucket and prefix")
            storage = make_storage_backend(settings)
            try:
                from app.storage.s3.dataset_upgrade_copy import create_legacy_backup, stage_legacy_upgrade
                if args.command == "backup-dataset-v1":
                    result = {"backup_created": True, "backup_sha256": create_legacy_backup(storage, args.backup_dir)}
                elif args.command == "stage-dataset-v2-upgrade":
                    result = stage_legacy_upgrade(storage, args.backup_dir)
                elif args.command in ("activate-dataset-v2-upgrade", "rollback-dataset-v2-upgrade"):
                    from app.storage.s3.dataset_upgrade_cutover import activate_legacy_upgrade, rollback_legacy_upgrade
                    operation = activate_legacy_upgrade if args.command == "activate-dataset-v2-upgrade" else rollback_legacy_upgrade
                    result = operation(storage, args.backup_dir)
                else:
                    operation = activate_empty if args.command == "activate-empty-dataset-v2" else plan_legacy_upgrade
                    result = operation(storage)
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0
            finally:
                storage.close()
        storage = make_storage_backend(get_settings())
        try:
            storage.initialize()
            result = asdict(storage.status()) if args.command == "status" else run_storage_self_test(storage)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        finally:
            storage.close()
    except Exception as exc:
        print(f"Storage operation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

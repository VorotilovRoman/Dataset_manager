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
            # Catalog columns are unchanged by the additive Stage 5 migrations.
            # Keep an explicit allowlist: unknown/new revisions still fail closed.
            if version not in (
                "0002_stage2_catalog", "0003_asset_search", "0004_annotation_revisions",
                "0005_dataset_catalog", "0006_dataset_split", "0007_dataset_publication",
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

"""Maintenance CLI. Never initializes, migrates, or replays source data."""
import argparse
import json
import os
from pathlib import Path
from contextlib import ExitStack

from app.storage.canonical_backup import BackupError, verify_backup, require
from app.storage.maintenance import integrity, export_backup


def target_settings(path):
    """Read explicit target identity; never inherit a source storage identity."""
    from dotenv import dotenv_values
    from app.core.config import Settings
    require(path.is_file(),"TARGET_PROFILE_REQUIRED")
    values={str(k).lower():v for k,v in dotenv_values(path,interpolate=False).items() if v is not None}
    mode=values.get("storage_mode")
    require(mode in ("sql","s3"),"TARGET_PROFILE_INVALID")
    fields=("database_url",) if mode=="sql" else ("s3_endpoint_url","s3_bucket","s3_prefix",
                                        "s3_region","s3_access_key","s3_secret_key")
    require(all(values.get(k) for k in fields),"TARGET_PROFILE_INVALID")
    if mode=="sql":
        from sqlalchemy.engine import make_url
        url=make_url(values["database_url"])
        if url.get_backend_name()=="sqlite":
            require(url.database not in (None,":memory:") and Path(url.database).is_absolute()
                    and Path(url.database).is_file(),"SQLITE_TARGET_NOT_INITIALIZED")
    # Supply every storage identity input explicitly. No default/source env
    # can redirect the target. Restore does not start Docker or migrate.
    selected={k:values[k] for k in fields}
    if mode=="s3":
        selected["s3_prefix"]=selected["s3_prefix"].strip("/")
        selected["s3_ca_bundle"]=values.get("s3_ca_bundle")
    return Settings(_env_file=None,storage_mode=mode,auto_migrate=False,
                    local_docker_autostart=False,local_docker_autocreate=False,
                    api_token="offline-maintenance-not-served",**selected)


def main(argv=None):
    parser=argparse.ArgumentParser(prog="idm storage")
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("check","export"):
        p=sub.add_parser(name)
        p.add_argument("--offline-confirmed",action="store_true",required=True,
                       help="Confirm backend/workers stopped and all writers excluded")
        if name=="export":
            p.add_argument("--output",type=Path,required=True)
    p=sub.add_parser("verify")
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--deep",action="store_true",required=True)
    p=sub.add_parser("restore")
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--target-profile",type=Path,required=True)
    p.add_argument("--offline-confirmed",action="store_true",required=True)
    p.add_argument("--dry-run",action="store_true")
    p.add_argument("--resume",action="store_true")
    p=sub.add_parser("migrate")
    p.add_argument("--source-profile",type=Path,required=True)
    p.add_argument("--target-profile",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--offline-confirmed",action="store_true",required=True)
    p=sub.add_parser("cutover")
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--source-profile",type=Path,required=True)
    p.add_argument("--target-profile",type=Path,required=True)
    p.add_argument("--offline-confirmed",action="store_true",required=True)
    p=sub.add_parser("rollback-cutover")
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--offline-confirmed",action="store_true",required=True)
    args=parser.parse_args(argv)
    backend=None
    source=None
    guard=ExitStack()
    try:
        from app.core.config import PROJECT_ROOT, STATE_ROOT
        from app.storage.maintenance_lock import exclusive
        if STATE_ROOT != PROJECT_ROOT:
            # Preserve caller-relative input/output arguments before changing cwd.
            for key in ("input", "output", "target_profile", "source_profile"):
                value = getattr(args, key, None)
                if value is not None:
                    setattr(args, key, value.resolve())
            os.chdir(STATE_ROOT)
        if args.command not in ("verify","cutover","rollback-cutover"):
            guard.enter_context(exclusive(STATE_ROOT))
        if args.command=="cutover":
            from app.storage.cutover import cutover
            result=cutover(STATE_ROOT,args.input,args.source_profile,args.target_profile,
                           offline_confirmed=args.offline_confirmed)
        elif args.command=="rollback-cutover":
            from app.storage.cutover import rollback
            result=rollback(STATE_ROOT,args.input,offline_confirmed=args.offline_confirmed)
        elif args.command=="verify":
            doc=verify_backup(args.input)
            result={"status":"pass","graph_sha256":doc["graph_sha256"],"counts":doc["counts"]}
        elif args.command=="migrate":
            from app.storage.factory import make_storage_backend
            from app.storage.canonical_restore import migrate
            source=make_storage_backend(target_settings(args.source_profile))
            backend=make_storage_backend(target_settings(args.target_profile))
            result=migrate(source,backend,args.output,offline_confirmed=args.offline_confirmed)
        elif args.command=="restore":
            from app.storage.factory import make_storage_backend
            from app.storage.canonical_restore import restore_backup
            backend=make_storage_backend(target_settings(args.target_profile))
            result=restore_backup(backend,args.input,offline_confirmed=args.offline_confirmed,
                                  resume=args.resume,dry_run=args.dry_run)
        else:
            from app.core.config import get_settings
            from app.storage.factory import make_storage_backend
            settings=get_settings()
            if settings.storage_mode=="sql":
                from sqlalchemy.engine import make_url
                url=make_url(settings.database_url)
                if url.get_backend_name()=="sqlite":
                    require(url.database not in (None,":memory:") and Path(url.database).is_file(),
                            "SQLITE_SOURCE_NOT_FOUND")
            backend=make_storage_backend(settings)
            if args.command=="check":
                result=integrity(backend)
            else:
                manifest,report=export_backup(backend,args.output,offline_confirmed=args.offline_confirmed)
                result={"status":"pass","graph_sha256":manifest["graph_sha256"],
                        "counts":manifest["counts"],"source_report":report}
        print(json.dumps(result,ensure_ascii=False,sort_keys=True))
        return 0 if result["status"]=="pass" else 1
    except BackupError as exc:
        print(json.dumps({"status":"fail","code":exc.code}))
        return 1
    except (Exception,KeyboardInterrupt):
        # Do not emit a DSN, token, object key or raw provider exception.
        print(json.dumps({"status":"fail","code":"MAINTENANCE_UNAVAILABLE"}))
        return 1
    finally:
        try:
            try:
                if backend is not None:
                    backend.close()
            finally:
                if source is not None:
                    source.close()
        finally:
            guard.close()


if __name__=="__main__":
    raise SystemExit(main())

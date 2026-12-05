"""Maintenance CLI. Never initializes, migrates, or replays source data."""
import argparse
import json
from pathlib import Path
import sys

from app.storage.canonical_backup import BackupError, verify_backup, require
from app.storage.maintenance import integrity, export_backup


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
    args=parser.parse_args(argv)
    backend=None
    try:
        if args.command=="verify":
            doc=verify_backup(args.input)
            result={"status":"pass","graph_sha256":doc["graph_sha256"],"counts":doc["counts"]}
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
        if backend is not None:
            backend.close()


if __name__=="__main__":
    raise SystemExit(main())

"""Consistent local SQLite snapshots with integrity and schema verification."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from tempfile import mkstemp

SCHEMA = "0010_history_compat"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic_json(path: Path, doc: dict) -> None:
    if path.is_symlink():
        raise ValueError("Unsafe JSON destination")
    fd, name = mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(doc, stream, sort_keys=True, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def check_db(path: Path) -> None:
    if not path.is_file() or path.resolve(strict=True) != path:
        raise ValueError("Missing or redirected SQLite database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("SQLite foreign key check failed")
        if conn.execute("SELECT version_num FROM schema_migrations").fetchall() != [(SCHEMA,)]:
            raise ValueError("Unsupported SQLite revision")


def snapshot(source: Path, target: Path) -> None:
    """Online SQLite backup API includes committed WAL bytes; no raw file copy."""
    check_db(source)
    if target.exists() or target.is_symlink():
        raise ValueError("Snapshot destination already exists")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=5)) as src:
        with closing(sqlite3.connect(target, timeout=5)) as dst:
            src.backup(dst)
    check_db(target)
    with target.open("rb+") as stream:
        os.fsync(stream.fileno())

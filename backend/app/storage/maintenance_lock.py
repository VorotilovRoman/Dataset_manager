"""Cooperative single-host maintenance exclusion.

One persistent OS lock file per project. Never unlink the lock file: doing
so could let another process lock a different inode. Process death releases
the kernel lock. This is not a distributed storage lease.
"""
from contextlib import contextmanager
from pathlib import Path
import os

from app.storage.canonical_backup import BackupError


def runtime(root):
    return Path(root).resolve() / "data" / "runtime"


@contextmanager
def exclusive(root):
    directory = runtime(root)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "storage-maintenance.lock"
    if path.is_symlink():
        raise BackupError("LOCK_PATH_INVALID")
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            elif os.name == "posix":
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                raise BackupError("LOCK_PLATFORM_UNSUPPORTED")
        except OSError as exc:
            raise BackupError("STORAGE_MAINTENANCE_BUSY") from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

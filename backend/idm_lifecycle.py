"""Local installed-process ownership; no PID-based termination."""
from __future__ import annotations

from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import re
import socket
import tempfile

HOST = "127.0.0.1"
PORT = 8000
MANAGED_PORTS = range(PORT, PORT + 11)
INSTANCE_HEADER = "X-IDM-Instance"
NONCE = re.compile(r"[a-f0-9]{32}")


class LifecycleError(RuntimeError):
    pass


class Busy(LifecycleError):
    pass


def runtime_dir(state: Path) -> Path:
    path = state / "data" / "runtime"
    path.mkdir(parents=True, exist_ok=True)
    if path.resolve() != path or not path.is_dir():
        raise LifecycleError("Unsafe runtime directory")
    return path


@contextmanager
def exclusive(path: Path):
    # Never unlink the lock file: another process could lock a different inode.
    if path.is_symlink():
        raise LifecycleError("Unsafe lifecycle lock")
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise Busy("Lifecycle operation already running") from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def backend_busy(runtime: Path) -> bool:
    try:
        with exclusive(runtime / "installed-backend.lock"):
            return False
    except Busy:
        return True


def validate_nonce(nonce: str) -> str:
    if not isinstance(nonce, str) or not NONCE.fullmatch(nonce):
        raise LifecycleError("Invalid instance identity")
    return nonce


def record_path(runtime: Path) -> Path:
    return runtime / "installed-backend.json"


def write_record(runtime: Path, nonce: str, app_root: Path, port: int = PORT) -> None:
    validate_nonce(nonce)
    path = record_path(runtime)
    if path.is_symlink():
        raise LifecycleError("Unsafe instance record")
    fd, name = tempfile.mkstemp(prefix=".instance-", dir=runtime)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"instance": nonce, "app": str(app_root), "pid": os.getpid(), "port": port}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def read_record(runtime: Path) -> dict | None:
    path = record_path(runtime)
    if path.is_symlink():
        raise LifecycleError("Unsafe instance record")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (UnicodeError, ValueError) as exc:
        raise LifecycleError("Invalid instance record") from exc
    if (not isinstance(doc, dict) or set(doc) - {"port"} != {"instance", "app", "pid"}
            or type(doc.get("port", PORT)) is not int or not 1024 <= doc.get("port", PORT) <= 65535
            or not isinstance(doc["app"], str) or not isinstance(doc["pid"], int)
            or doc["pid"] <= 0):
        raise LifecycleError("Invalid instance record")
    doc.setdefault("port", PORT)
    validate_nonce(doc["instance"])
    return doc


def stop_path(runtime: Path, nonce: str) -> Path:
    return runtime / ("stop-" + validate_nonce(nonce))


def request_stop(runtime: Path, nonce: str) -> None:
    path = stop_path(runtime, nonce)
    try:
        with path.open("x", encoding="ascii"):
            pass
    except FileExistsError:
        if not path.is_file() or path.is_symlink():
            raise LifecycleError("Unsafe stop request")


def bind_listener(port: int = PORT) -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, port))
        listener.listen()
        return listener
    except BaseException:
        listener.close()
        raise

"""Exclusive loopback preflight for Windows distribution acceptance."""
import socket
import time

ADDRESS = ("127.0.0.1", 8000)


def probe():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(ADDRESS)


def wait_for_qa_port(timeout=300):
    # The historical ZIP and rollback launcher cannot follow a port override.
    deadline = time.monotonic() + timeout
    waiting = False
    while True:
        try:
            probe()
        except OSError as exc:
            code = getattr(exc, "winerror", None) or exc.errno
            if code not in (10013, 10048):
                raise
            if not waiting:
                from open_installed import diagnose_port
                print(f"[QA] Upgrade and rollback require 127.0.0.1:8000. "
                      f"Waiting up to {timeout}s. Close the owning app if safe. "
                      "No process will be stopped. Ctrl+C cancels.", flush=True)
                diagnose_port()
                print("[QA] Waiting for port 8000...", flush=True)
                waiting = True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("127.0.0.1:8000 still unavailable. Free port 8000 or use "
                                 "a disposable Windows VM without this reservation. "
                                 f"Windows error {code}") from exc
            time.sleep(min(2, remaining))
        else:
            if waiting:
                print("[QA] Port 8000 available. Continuing.", flush=True)
            return

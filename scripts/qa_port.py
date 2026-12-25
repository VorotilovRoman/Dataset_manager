"""Probe loopback availability, then use only the installed server's verified endpoint."""
import errno
import socket


def probe(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", port))


def available_port(*, announce=True):
    from installed_manager import MANAGED_PORTS
    for port in MANAGED_PORTS:
        try:
            probe(port)
        except OSError as exc:
            code = getattr(exc, "winerror", None) or exc.errno
            if code not in (10013, 10048, errno.EACCES, errno.EADDRINUSE):
                raise
        else:
            if announce and port != 8000:
                print(f"[QA] 8000 unavailable. Free loopback port: {port}. "
                      "No process stopped.", flush=True)
            return port
    raise ValueError("No free loopback port in 8000-8010. No process stopped.")


def verified_instance(root):
    from installed_dispatch import active_app
    from installed_manager import (MANAGED_PORTS, backend_busy, installation_state,
                                   owned_record, ready, runtime_dir)
    app = active_app(root)
    runtime = runtime_dir(installation_state(app))
    record = owned_record(runtime, app)
    port = record["port"]
    if port not in MANAGED_PORTS or not backend_busy(runtime) or not ready(record["instance"], port):
        raise RuntimeError("Cannot confirm installed backend identity and port")
    return record

"""Loopback-only one-hop TCP fault proxy for real backend -> disposable S3.

This proxy is a test fixture, never a public relay. The upstream is an
attested ephemeral SILO/MinIO container published on 127.0.0.1. It supports
controlled socket loss *inside* a PUT request body or GET response body,
after a configurable number of raw bytes. It never edits S3 object data.

Every accepted connection handles one request. The proxy asks the upstream
for Connection: close to force fresh connections between independent S3
calls, making PUT/GET injection deterministic despite urllib3 pooling.
A request with a signed Connection header is rejected, never rewritten.
"""
from __future__ import annotations

from contextlib import contextmanager
import re
import select
import socket
import socketserver
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class FaultSnapshot:
    mode: str
    cutoff: int
    cut_count: int
    cut_bytes: int


class S3FaultGate:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._method = ""
        self._limit = 0
        self._cuts = 0
        self._last_bytes = 0
        self.fired = threading.Event()

    def arm(self, method: str, *, after_bytes: int) -> None:
        if method not in ("PUT", "GET") or not 1024 <= after_bytes <= 128 * 1024 * 1024:
            raise ValueError("S3 fault must be PUT or GET after 1KiB..128MiB")
        with self._lock:
            self._method = method
            self._limit = after_bytes
            self._cuts = 0
            self._last_bytes = 0
            self.fired.clear()

    def disarm(self) -> None:
        with self._lock:
            self._method = ""
            self._limit = 0

    def for_request(self, method: str) -> int:
        with self._lock:
            return self._limit if self._method == method else 0

    def cut(self, n: int) -> None:
        with self._lock:
            self._cuts += 1
            self._last_bytes = n
            self.fired.set()

    def snapshot(self) -> FaultSnapshot:
        with self._lock:
            return FaultSnapshot(self._method, self._limit,
                                 self._cuts, self._last_bytes)


def require_loopback_upstream(host: str, port: int) -> None:
    if host != "127.0.0.1" or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("S3 fault proxy may forward ONLY to 127.0.0.1")


def _read_headers(source: socket.socket) -> tuple[bytes, bytes, str]:
    """Receive at most 64 KiB of the first HTTP request header."""
    chunks = bytearray()
    while b"\r\n\r\n" not in chunks:
        part = source.recv(4096)
        if not part:
            raise ConnectionError("Incomplete first HTTP request header")
        chunks.extend(part)
        if len(chunks) > 65536:
            raise ConnectionError("Oversized S3 request header")
    header, remainder = bytes(chunks).split(b"\r\n\r\n", 1)
    line = header.split(b"\r\n", 1)[0]
    try:
        method, path, version = line.decode("ascii").split(" ", 2)
    except (UnicodeError, ValueError) as exc:
        raise ConnectionError("Malformed S3 HTTP request") from exc
    if method not in ("GET", "PUT", "POST", "HEAD", "DELETE") or version not in (
            "HTTP/1.1", "HTTP/1.0") or not path.startswith("/"):
        raise ConnectionError("Unexpected S3 proxy request")
    # Connection: close is a hop-by-hop transport setting. Do not interfere
    # with SigV4 signed headers or the transmitted Content-Length/body.
    headers = header.split(b"\r\n")
    for part in headers[1:]:
        if part.lower().startswith(b"authorization:") and b"connection" in part.lower().split(
                b"signedheaders=", 1)[-1].split(b",", 1)[0].split(b"signature=", 1)[0]:
            raise ConnectionError("Refusing to modify signed Connection header")
    header = b"\r\n".join(
        part for part in headers
        if not part.lower().startswith(b"connection:")
    ) + b"\r\nConnection: close"
    return header + b"\r\n\r\n", remainder, method


class _LoopbackHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        server = self.server
        if not isinstance(server, _LoopbackS3Server):
            return
        client = self.request
        client.settimeout(120)
        target = None
        try:
            header, remainder, method = _read_headers(client)
            threshold = server.gate.for_request(method)
            target = socket.create_connection(("127.0.0.1", server.upstream_port),
                                              timeout=30)
            target.settimeout(120)
            target.sendall(header)
            # PUT counts only actual upload payload, not headers. All requests
            # preserve exact bytes and ordering; only the connection is cut.
            sent = 0
            if remainder:
                sent = self._forward(client, target, remainder,
                                     threshold if method == "PUT" else 0, sent,
                                     server.gate)
                if sent < 0:
                    return
            idle_start = time.monotonic()
            upstream_bytes = 0
            while not server.stopping.is_set():
                ready, _, _ = select.select([client, target], [], [], 0.15)
                if not ready:
                    if time.monotonic() - idle_start > 120:
                        return
                    continue
                idle_start = time.monotonic()
                for source in ready:
                    data = source.recv(256 * 1024)
                    if not data:
                        return
                    if source is client:
                        sent = self._forward(client, target, data,
                                             threshold if method == "PUT" else 0,
                                             sent, server.gate)
                        if sent < 0:
                            return
                    else:
                        upstream_bytes = self._forward(target, client, data,
                                                       threshold if method == "GET" else 0,
                                                       upstream_bytes, server.gate)
                        if upstream_bytes < 0:
                            return
        except (OSError, ConnectionError, ValueError):
            return
        finally:
            for sock in (client, target):
                if sock is not None:
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    try:
                        sock.close()
                    except OSError:
                        pass

    @staticmethod
    def _forward(source: socket.socket, dest: socket.socket,
                 data: bytes, threshold: int, previous: int,
                 gate: S3FaultGate) -> int:
        if threshold and previous + len(data) >= threshold:
            forwarded = max(0, threshold - previous)
            if forwarded:
                dest.sendall(data[:forwarded])
            gate.cut(previous + forwarded)
            # Close BOTH sockets in finally; never report a complete object.
            return -1
        dest.sendall(data)
        return previous + len(data)


class _LoopbackS3Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, upstream_port: int, gate: S3FaultGate):
        require_loopback_upstream("127.0.0.1", upstream_port)
        self.upstream_port = upstream_port
        self.gate = gate
        self.stopping = threading.Event()
        super().__init__(("127.0.0.1", 0), _LoopbackHandler)


@contextmanager
def s3_fault_proxy(upstream_port: int):
    require_loopback_upstream("127.0.0.1", upstream_port)
    gate = S3FaultGate()
    server = _LoopbackS3Server(upstream_port, gate)
    thread = threading.Thread(target=server.serve_forever, daemon=True,
                              name="stage3-i-s3-disposable-fault-proxy")
    thread.start()
    try:
        yield server.server_address[1], gate
    finally:
        gate.disarm()
        server.stopping.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        if thread.is_alive():
            raise RuntimeError("S3 fault proxy thread did not terminate")

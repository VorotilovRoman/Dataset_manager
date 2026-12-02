"""Loopback-only one-hop TCP fault proxy for real backend -> disposable S3.

This proxy is a test fixture, never a public relay. The upstream is an
attested ephemeral SILO/MinIO container published on 127.0.0.1. It supports
controlled socket loss *inside* a PUT request body or GET response body,
or before an explicitly targeted journal DELETE reaches the provider,
after a configurable number of BODY bytes (excluding HTTP headers). It never edits S3 object data.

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
        self._path_contains = None
        self._after_commit = False
        self._cuts = 0
        self._last_bytes = 0
        self.fired = threading.Event()

    def arm(self, method: str, *, after_bytes: int,
            path_contains: str | None = None) -> None:
        minimum = 1 if path_contains is not None else 1024
        if (method not in ("PUT", "GET", "DELETE")
                or (method == "DELETE" and (
                    after_bytes != 0 or path_contains is None))
                or (method != "DELETE"
                    and not minimum <= after_bytes <= 128 * 1024 * 1024)
                or (path_contains is not None and (
                    not isinstance(path_contains, str)
                    or not 4 <= len(path_contains) <= 256
                    or any(char in path_contains for char in "\r\n?%")))):
            raise ValueError("S3 fault needs PUT/GET body cutoff or targeted DELETE pre-dispatch")
        with self._lock:
            self._after_commit = False
            self._method = method
            self._limit = after_bytes
            self._path_contains = path_contains
            self._cuts = 0
            self._last_bytes = 0
            self.fired.clear()

    def arm_after_commit(self, method: str, *, path_contains: str) -> None:
        if method not in ("PUT", "DELETE") or not isinstance(path_contains, str) or not 4 <= len(path_contains) <= 256 or any(c in path_contains for c in "\r\n?%"):
            raise ValueError("Post-commit loss requires targeted PUT/DELETE")
        with self._lock:
            self._method = method
            self._limit = 0
            self._path_contains = path_contains
            self._after_commit = True
            self._cuts = self._last_bytes = 0
            self.fired.clear()

    def after_commit_for(self, method: str, path: str) -> bool:
        with self._lock:
            return self._after_commit and method == self._method and self._path_contains in path

    def disarm(self) -> None:
        with self._lock:
            self._after_commit = False
            self._method = ""
            self._limit = 0
            self._path_contains = None

    def for_request(self, method: str, path: str = "") -> int:
        with self._lock:
            return self._limit if (self._method == method
                and (self._path_contains is None
                     or self._path_contains in path)) else 0

    def cut_before_request(self, method: str, path: str) -> bool:
        """Drop targeted journal DELETE before dispatch to S3.

        The intent must remain on the provider, because the crash/replay
        test verifies the metadata+audit phase has already committed.
        """
        with self._lock:
            match = (not self._after_commit and self._method == "DELETE" and method == "DELETE"
                     and self._path_contains is not None
                     and self._path_contains in path)
            if match:
                self._cuts += 1
                self._last_bytes = 0
                self.fired.set()
            return match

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
            request_path = header.split(b" ", 2)[1].decode("ascii")
            if server.gate.cut_before_request(method, request_path):
                return
            threshold = server.gate.for_request(method, request_path)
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
            # GET cut limits count response BODY only. Preserve full HTTP
            # status and headers regardless of recv() fragmentation.
            get_relay = _GetResponseBodyRelay(client, threshold, server.gate) if method == "GET" else None
            upstream_bytes = 0
            drop_response = _CommittedResponseRelay(client, server.gate) if server.gate.after_commit_for(method, request_path) else None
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
                        if drop_response is not None:
                            if not drop_response.feed(data):
                                return
                        elif get_relay is not None:
                            if not get_relay.feed(data):
                                return
                        else:
                            upstream_bytes = self._forward(
                                target, client, data, 0, upstream_bytes, server.gate)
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


class _CommittedResponseRelay:
    """Forward interim 1xx, withhold complete final 2xx before closing socket."""
    def __init__(self, client, gate):
        self.client, self.gate = client, gate
        self.buffer = bytearray()
        self.passthrough = False

    def feed(self, data):
        if self.passthrough:
            self.client.sendall(data)
            return True
        self.buffer.extend(data)
        while True:
            end = self.buffer.find(b"\r\n\r\n")
            if end < 0:
                if len(self.buffer) > 65536:
                    raise ConnectionError("Oversized S3 response header")
                return True
            if end > 65536:
                raise ConnectionError("Oversized S3 response header")
            head = bytes(self.buffer[:end+4])
            del self.buffer[:end+4]
            parts = head.split(b"\r\n",1)[0].split()
            if len(parts) < 2 or not parts[0].startswith(b"HTTP/1."):
                raise ConnectionError("Invalid S3 response status")
            status = int(parts[1])
            if 100 <= status < 200:
                self.client.sendall(head)
                continue
            if 200 <= status < 300:
                self.gate.cut(0)
                return False
            self.client.sendall(head + bytes(self.buffer))
            self.buffer.clear()
            self.passthrough = True
            return True


class _GetResponseBodyRelay:
    """Exact HTTP-body byte gate, independent of response header length.

    Split header delimiters across recv() calls are supported. Buffer only
    up to 64 KiB of response headers; do not alter S3 payload or HTTP bytes.
    """

    def __init__(self, client: socket.socket, cutoff: int,
                 gate: S3FaultGate) -> None:
        self.client = client
        self.cutoff = cutoff
        self.gate = gate
        self._headers = bytearray()
        self._headers_done = False
        self.body_forwarded = 0

    def feed(self, data: bytes) -> bool:
        if not self._headers_done:
            self._headers.extend(data)
            marker = self._headers.find(b"\r\n\r\n")
            if marker < 0:
                if len(self._headers) > 65536:
                    raise ConnectionError("S3 response headers exceed 64 KiB")
                return True
            marker += 4
            if marker > 65536:
                raise ConnectionError("S3 response headers exceed 64 KiB")
            headers = bytes(self._headers[:marker])
            body = bytes(self._headers[marker:])
            self._headers.clear()
            if not headers.startswith(b"HTTP/1."):
                raise ConnectionError("Invalid S3 response status line")
            self.client.sendall(headers)
            self._headers_done = True
        else:
            body = data

        if self.cutoff and self.body_forwarded + len(body) >= self.cutoff:
            remaining = self.cutoff - self.body_forwarded
            if remaining > 0:
                self.client.sendall(body[:remaining])
            self.body_forwarded += max(0, remaining)
            self.gate.cut(self.body_forwarded)
            return False
        self.client.sendall(body)
        self.body_forwarded += len(body)
        return True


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

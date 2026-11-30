"""Thread-safe interruption of real Asset HTTP I/O.

An HTTP/1.0/Connection: close response may detach the TCP socket from
HTTPConnection in getresponse() *before* the body is read. Retain the socket
separately so cancelling the Qt worker interrupts a blocked response.read().
Cancellation of the client cannot roll back a server-side committed POST.
"""
from __future__ import annotations

import socket
import time
from http.client import HTTPConnection
from threading import Event, Lock

from frontend_2.app.api.client import ApiError


class TransferControl:
    """Owns the active connection and socket for one upload/download."""

    def __init__(self, max_seconds: float = 300.0):
        self._stopped = Event()
        self._lock = Lock()
        self._connection: HTTPConnection | None = None
        self._socket: socket.socket | None = None
        self._reason = "TRANSFER_CANCELLED"
        self._deadline = time.monotonic() + max(0.0, max_seconds)

    @property
    def cancelled(self) -> bool:
        return self._stopped.is_set()

    def cancel(self, *, timeout: bool = False) -> None:
        with self._lock:
            if not self._stopped.is_set():
                self._reason = "TRANSFER_TIMEOUT" if timeout else "TRANSFER_CANCELLED"
                self._stopped.set()
            conn, held_socket = self._connection, self._socket
        # HTTPConnection.getresponse() may already have set conn.sock=None
        # while its HTTPResponse still owns an open socket.makefile().
        current_socket = conn.sock if conn is not None else None
        for sock in (held_socket, current_socket):
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except (OSError, ValueError):
                    pass
        if conn is not None:
            try:
                conn.close()
            except (OSError, ValueError):
                pass

    def check(self) -> None:
        if not self._stopped.is_set() and time.monotonic() >= self._deadline:
            self.cancel(timeout=True)
        if self._stopped.is_set():
            if self._reason == "TRANSFER_TIMEOUT":
                raise ApiError("Превышено время передачи", code="TRANSFER_TIMEOUT")
            raise ApiError("Передача отменена пользователем", code="TRANSFER_CANCELLED")

    def bind(self, connection: HTTPConnection) -> None:
        with self._lock:
            if not self._stopped.is_set():
                self._connection = connection
        self.check()

    def track_socket(self, connection: HTTPConnection) -> None:
        """Snapshot the connected socket before getresponse may detach it.

        Also bound a blocked recv/send by the *remaining total deadline*,
        rather than waiting for the (possibly much longer) client timeout.
        """
        with self._lock:
            if self._connection is connection and not self._stopped.is_set():
                sock = connection.sock
                self._socket = sock
                if sock is not None:
                    remaining = max(0.001, self._deadline - time.monotonic())
                    current = sock.gettimeout()
                    if current is None or current > remaining:
                        sock.settimeout(remaining)
        self.check()

    def release(self, connection: HTTPConnection) -> None:
        with self._lock:
            if self._connection is connection:
                self._connection = None
                self._socket = None

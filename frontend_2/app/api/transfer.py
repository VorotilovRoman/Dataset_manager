"""Thread-safe interruption of real Asset HTTP I/O.

An HTTP/1.0/Connection: close response may detach the TCP socket from
HTTPConnection in getresponse() *before* the body is read. Retain the socket
separately so cancelling the Qt worker interrupts a blocked response.read().
Cancellation of the client cannot roll back a server-side committed POST.
"""
from __future__ import annotations

import select
import socket
import time
from http.client import HTTPConnection
from threading import Event, Lock, Timer

from frontend_2.app.api.client import ApiError


class TransferControl:
    """Owns the active connection and socket for one upload/download."""

    def __init__(self, max_seconds: float = 300.0):
        self._stopped = Event()
        self._reading_body = Event()
        self._lock = Lock()
        self._connection: HTTPConnection | None = None
        self._socket: socket.socket | None = None
        self._timer: Timer | None = None
        self._reason = "TRANSFER_CANCELLED"
        self._deadline = time.monotonic() + max(0.0, max_seconds)

    def mark_reading_body(self) -> None:
        """Signal that a binary response body will be consumed now.

        Allows real TCP acceptance tests to cancel the actual blocking reader,
        not merely race its connection establishment.
        """
        self.check()
        self._reading_body.set()

    def wait_until_reading_body(self, timeout: float) -> bool:
        return self._reading_body.wait(timeout)

    @property
    def cancelled(self) -> bool:
        return self._stopped.is_set()

    def cancel(self, *, timeout: bool = False) -> None:
        with self._lock:
            if not self._stopped.is_set():
                self._reason = "TRANSFER_TIMEOUT" if timeout else "TRANSFER_CANCELLED"
                self._stopped.set()
            conn, held_socket, timer = self._connection, self._socket, self._timer
            self._timer = None
        if timer is not None:
            timer.cancel()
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
        """Retain the FD after HTTP/1.0 getresponse detaches it.

        Socket recv timeout alone is not an absolute deadline if an upstream
        trickles bytes. A daemon watchdog enforces it even during blocking I/O.
        """
        timer: Timer | None = None
        with self._lock:
            if self._connection is connection and not self._stopped.is_set():
                sock = connection.sock
                self._socket = sock
                remaining = max(0.001, self._deadline - time.monotonic())
                if sock is not None:
                    current = sock.gettimeout()
                    if current is None or current > remaining:
                        sock.settimeout(remaining)
                if self._timer is None:
                    timer = Timer(remaining, self.cancel, kwargs={"timeout": True})
                    timer.daemon = True
                    self._timer = timer
        if timer is not None:
            timer.start()
        self.check()

    def wait_for_body_data(self, *, interval: float = 0.1,
                           idle_seconds: float | None = None) -> None:
        """Poll the socket before blocking HTTP response header/body I/O.

        On Windows, shutdown() from another thread is not a portable
        guarantee that an already blocked BufferedReader.recv() wakes promptly.
        Poll first and check cancellation independently before a stalled read
        or before waiting for a POST response. Requests use Connection: close:
        buffered bytes left over from header parsing still drain when the peer
        closes, even if select() cannot see BufferedReader's private buffer.
        """
        idle_deadline = (time.monotonic() + max(0.001, idle_seconds)
                         if idle_seconds is not None else None)
        with self._lock:
            sock = self._socket
        if sock is None:
            self.check()
            raise ApiError("HTTP-соединение ещё не готово", code="TRANSFER_SOCKET_MISSING")

        while True:
            self.check()
            remaining = self._deadline - time.monotonic()
            if idle_deadline is not None:
                remaining = min(remaining, idle_deadline - time.monotonic())
            if remaining <= 0:
                self.cancel(timeout=True)
                self.check()
            try:
                # SSLSocket may hold decrypted bytes while its FD is not ready.
                pending = getattr(sock, "pending", None)
                if pending is not None and pending() > 0:
                    self.check()
                    return
                ready, _, _ = select.select(
                    [sock], [], [], min(max(0.001, interval), remaining),
                )
            except (OSError, ValueError):
                self.check()
                raise ApiError("Сокет загрузки недоступен",
                               code="TRANSFER_SOCKET_CLOSED") from None
            if ready:
                self.check()
                return

    def release(self, connection: HTTPConnection) -> None:
        with self._lock:
            if self._connection is connection:
                self._connection = None
                self._socket = None
                timer = self._timer
                self._timer = None
            else:
                timer = None
        if timer is not None:
            timer.cancel()

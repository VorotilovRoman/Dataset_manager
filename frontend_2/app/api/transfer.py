"""Cooperative binary transfer abort for the HTTP-only PySide6 Asset client.

Cancelling a socket is client-side only: a POST can still commit server-side.
GUI must invalidate late callbacks and reconcile the Asset catalog.
"""
from __future__ import annotations

import socket
import time
from http.client import HTTPConnection
from threading import Event, Lock

from frontend_2.app.api.client import ApiError


class TransferControl:
    """Thread-safe cancellation plus a total transfer deadline."""

    def __init__(self, max_seconds: float = 300.0):
        self._stopped = Event()
        self._lock = Lock()
        self._connection: HTTPConnection | None = None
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
            conn = self._connection
        if conn is not None:
            # shutdown interrupts a blocked recv/send on supported sockets,
            # unlike simply hiding a QThread success callback.
            sock = conn.sock
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            try:
                conn.close()
            except OSError:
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

    def release(self, connection: HTTPConnection) -> None:
        with self._lock:
            if self._connection is connection:
                self._connection = None

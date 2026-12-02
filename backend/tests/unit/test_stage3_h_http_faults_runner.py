"""Unit safety tests for isolated real-TCP Stage3-H fault probe."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from run_stage3_http_faults import abort_after_first_chunk, fetch_verified, parse_args


def test_default_smoke_and_explicit_full():
    small = parse_args([])
    assert (small.size_mib, small.clients, small.aborts) == (4, 4, 3)
    full = parse_args(["--full"])
    assert (full.size_mib, full.clients, full.aborts) == (16, 8, 6)


def test_streamed_complete_get_sha_and_socket_closed(monkeypatch):
    import hashlib

    data = b"abc" * 300
    sha = hashlib.sha256(data).hexdigest()
    made = []

    class FakeResponse:
        status = 200

        def __init__(self):
            self.body = BytesIO(data)

        def getheader(self, key):
            return {"X-Content-SHA256": sha,
                    "Content-Length": str(len(data))}.get(key)

        def read(self, size):
            return self.body.read(size)

    class Connection:
        closed = False
        def __init__(self):
            self.response = FakeResponse()
        def request(self, method, path, headers):
            assert method == "GET" and path.endswith("/file")
        def getresponse(self):
            return self.response
        def close(self):
            self.closed = True

    def connection(*args, **kwargs):
        c = Connection()
        made.append(c)
        return c

    monkeypatch.setattr("run_stage3_http_faults._connection", connection)
    assert fetch_verified("unused", "token", "asset-id", len(data), sha) == len(data)
    assert len(made) == 1 and made[0].closed


def test_tcp_abort_reads_only_prefix_and_closes(monkeypatch):
    from unittest.mock import Mock

    made = []

    class FakeResponse:
        status = 200
        def getheader(self, key):
            return {"X-Content-SHA256": "sha",
                    "Content-Length": str(4 * 1024 * 1024)}.get(key)
        def read(self, size):
            assert 0 < size <= 32 * 1024
            return b"partial" * 10

    class Connection:
        def __init__(self):
            self.sock = Mock()
            self.closed = False
        def request(self, method, path, headers):
            assert method == "GET"
        def getresponse(self):
            return FakeResponse()
        def close(self):
            self.closed = True

    def connection(*args, **kwargs):
        c = Connection()
        made.append(c)
        return c

    monkeypatch.setattr("run_stage3_http_faults._connection", connection)
    assert abort_after_first_chunk("unused", "token", "asset", 4 * 1024 * 1024, "sha") == 70
    assert made[0].closed and made[0].sock.shutdown.call_count == 1


def test_stream_rejects_wrong_sha_even_with_http_200(monkeypatch):
    class Response:
        status = 200
        def getheader(self, key):
            return {"X-Content-SHA256": "expected",
                    "Content-Length": "3"}.get(key)
        def __init__(self):
            self.data = BytesIO(b"bad")
        def read(self, size):
            return self.data.read(size)
    class Connection:
        closed = False
        def request(self, *args, **kwargs):
            pass
        def getresponse(self):
            return Response()
        def close(self):
            self.closed = True
    conn = Connection()
    monkeypatch.setattr("run_stage3_http_faults._connection",
                        lambda *_args, **_kwargs: conn)
    with pytest.raises(RuntimeError, match="SHA/length mismatch"):
        fetch_verified("unused", "token", "asset", 3, "expected")
    assert conn.closed

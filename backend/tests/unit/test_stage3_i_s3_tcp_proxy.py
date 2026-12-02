"""Isolated unit tests for actual raw TCP cuts between uvicorn and S3.

Only localhost fake HTTP servers are used here; no Docker/real S3 needed.
The separately opt-in integration runner uses a disposable SILO container.
"""
from __future__ import annotations

from contextlib import contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
import socket
import threading

import pytest

from scripts.stage3_i_s3_tcp_proxy import (
    S3FaultGate, _GetResponseBodyRelay, _read_headers,
    require_loopback_upstream, s3_fault_proxy,
)
from scripts.run_stage3_i_s3_tcp_live import (
    assert_s3_failure, parse_args,
)

PAYLOAD = b"x" * (2 * 1024 * 1024)


@contextmanager
def fake_s3():
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_args):
            return

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(PAYLOAD)))
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                self.wfile.write(PAYLOAD)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_PUT(self):
            size = int(self.headers.get("Content-Length", "-1"))
            self.connection.settimeout(4)
            try:
                received = self.rfile.read(size)
                if len(received) == size:
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.send_header("Connection", "close")
                    self.end_headers()
            except (OSError, ConnectionError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


def test_s3_fault_gate_targeted_metadata_put_only_matches_path():
    gate = S3FaultGate()
    gate.arm("PUT", after_bytes=1, path_contains="records/asset_links/")
    assert gate.for_request("PUT", "/bucket/records/asset_links/p/a.json") == 1
    assert gate.for_request("PUT", "/bucket/system/assets/transactions/x.json") == 0
    assert gate.for_request("GET", "/bucket/records/asset_links/p/a.json") == 0
    gate.disarm()
    assert gate.for_request("PUT", "/bucket/records/asset_links/p/a.json") == 0


def test_s3_fault_gate_requires_safe_path_target_and_bounded_cutoff():
    gate = S3FaultGate()
    for target in ("", "a", "bad?query", "bad%key", "x" * 300):
        with pytest.raises(ValueError):
            gate.arm("PUT", after_bytes=1, path_contains=target)
    with pytest.raises(ValueError):
        gate.arm("PUT", after_bytes=0, path_contains="records/asset_links/")
    with pytest.raises(ValueError):
        gate.arm("PUT", after_bytes=1)
    gate.arm("PUT", after_bytes=1, path_contains="records/asset_links/")
    assert gate.snapshot().cut_count == 0


def test_s3_gate_targeted_journal_delete_is_pre_dispatch_only():
    gate = S3FaultGate()
    gate.arm("DELETE", after_bytes=0,
             path_contains="system/assets/transactions/")
    assert not gate.cut_before_request(
        "DELETE", "/bucket/records/assets/other.json")
    assert not gate.cut_before_request(
        "PUT", "/bucket/system/assets/transactions/one.json")
    assert gate.snapshot().cut_count == 0
    assert gate.cut_before_request(
        "DELETE", "/bucket/system/assets/transactions/one.json")
    assert gate.snapshot().cut_count == 1
    assert gate.snapshot().cut_bytes == 0
    gate.disarm()
    assert not gate.cut_before_request(
        "DELETE", "/bucket/system/assets/transactions/one.json")


def test_s3_gate_rejects_untargeted_delete_and_nonzero_delete_cutoff():
    gate = S3FaultGate()
    for kwargs in (
        {"after_bytes": 0},
        {"after_bytes": 1, "path_contains": "system/assets/transactions/"},
        {"after_bytes": 1024, "path_contains": "system/assets/transactions/"},
    ):
        with pytest.raises(ValueError):
            gate.arm("DELETE", **kwargs)


def test_s3_proxy_physically_drops_targeted_delete_before_upstream():
    reached_upstream = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_args):
            return

        def do_DELETE(self):
            reached_upstream.set()
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=upstream.serve_forever, daemon=True)
    worker.start()
    try:
        with s3_fault_proxy(upstream.server_address[1]) as (port, gate):
            target = "/bucket/system/assets/transactions/journal.json"
            gate.arm("DELETE", after_bytes=0,
                     path_contains="system/assets/transactions/")
            connection = http.client.HTTPConnection(
                "127.0.0.1", port, timeout=8)
            try:
                connection.request("DELETE", target)
                with pytest.raises((http.client.RemoteDisconnected,
                                    http.client.HTTPException, OSError)):
                    connection.getresponse()
            finally:
                connection.close()
            assert gate.fired.wait(timeout=2)
            assert gate.snapshot().cut_count == 1
            assert gate.snapshot().cut_bytes == 0
            assert not reached_upstream.is_set()

            gate.disarm()
            connection = http.client.HTTPConnection(
                "127.0.0.1", port, timeout=8)
            try:
                connection.request("DELETE", target)
                response = connection.getresponse()
                assert response.status == 204
                response.read()
                assert reached_upstream.wait(timeout=2)
            finally:
                connection.close()
    finally:
        upstream.shutdown()
        upstream.server_close()
        worker.join(timeout=3)


def test_s3_fault_gate_new_asset_metadata_does_not_cut_link_or_intent():
    gate = S3FaultGate()
    gate.arm("PUT", after_bytes=1, path_contains="records/assets/")
    assert gate.for_request("PUT", "/isolated/records/assets/asset.json") == 1
    assert gate.for_request(
        "PUT", "/isolated/records/asset_links/project/asset.json") == 0
    assert gate.for_request(
        "PUT", "/isolated/system/assets/transactions/intent.json") == 0
    assert gate.for_request(
        "PUT", "/isolated/blobs/assets/1234") == 0


def test_s3_live_runner_requires_new_asset_recovery_two_audit_gate():
    script = (Path(__file__).resolve().parents[3] /
              "scripts/run_stage3_i_s3_tcp_live.py").read_text(encoding="utf-8")
    assert 'path_contains="records/assets/"' in script
    assert 'len(intent_doc.get("audits", [])) != 2' in script
    assert 'audit_before_new + 2' in script
    assert '"journal_new_asset_metadata_tcp_fault": new_asset_journal' in script
    assert 'if page.get("total") != 2:' in script


def test_s3_tcp_proxy_rejects_nonloopback_or_invalid_port():
    for host, port in (("example.com", 9000), ("0.0.0.0", 9000),
                       ("127.0.0.1", 0), ("localhost", 9000)):
        with pytest.raises(ValueError):
            require_loopback_upstream(host, port)
    require_loopback_upstream("127.0.0.1", 9000)


def test_s3_fault_gate_requires_explicit_method_and_byte_threshold():
    gate = S3FaultGate()
    for method, n in (("HEAD", 2048), ("POST", 2048), ("GET", 100),
                      ("PUT", 129 * 1024 * 1024)):
        with pytest.raises(ValueError):
            gate.arm(method, after_bytes=n)
    gate.arm("GET", after_bytes=4096)
    assert gate.for_request("PUT") == 0
    assert gate.for_request("GET") == 4096
    gate.cut(4096)
    assert gate.fired.is_set() and gate.snapshot().cut_count == 1
    gate.disarm()
    assert gate.for_request("GET") == 0


def test_s3_proxy_pass_through_get_preserves_exact_bytes():
    with fake_s3() as upstream:
        with s3_fault_proxy(upstream) as (port, gate):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
            try:
                connection.request("GET", "/originals/sha")
                response = connection.getresponse()
                assert response.status == 200
                assert response.read() == PAYLOAD
                assert gate.snapshot().cut_count == 0
            finally:
                connection.close()


def test_s3_proxy_cuts_get_inside_full_http_body():
    with fake_s3() as upstream:
        with s3_fault_proxy(upstream) as (port, gate):
            gate.arm("GET", after_bytes=32768)
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
            try:
                connection.request("GET", "/originals/sha")
                response = connection.getresponse()
                try:
                    received = response.read()
                except (http.client.IncompleteRead, ConnectionResetError, OSError):
                    received = b""
                assert len(received) != len(PAYLOAD)
                assert gate.fired.wait(timeout=2)
                assert gate.snapshot().cut_count >= 1
                assert gate.snapshot().cut_bytes == 32768
            finally:
                connection.close()


def test_s3_get_cut_is_exact_body_offset_not_response_headers():
    class FakeSocket:
        def __init__(self):
            self.buf = bytearray()
        def sendall(self, data):
            self.buf.extend(data)

    client = FakeSocket()
    gate = S3FaultGate()
    gate.arm("GET", after_bytes=1024)
    relay = _GetResponseBodyRelay(client, 1024, gate)
    head = b"HTTP/1.1 200 OK\r\nContent-Length: 4096\r\nX-Test: padding\r\n\r\n"
    assert relay.feed(head[:9])
    assert relay.feed(head[9:-3])
    assert relay.feed(head[-3:] + b"x" * 100)
    assert relay.feed(b"x" * 300)
    assert relay.feed(b"x" * 623)
    assert not relay.feed(b"x" * 10)
    assert bytes(client.buf) == head + b"x" * 1024
    assert relay.body_forwarded == gate.snapshot().cut_bytes == 1024
    assert gate.snapshot().cut_count == 1


def test_s3_get_cut_with_headers_and_body_in_one_tcp_packet():
    class FakeSocket:
        def __init__(self):
            self.sent = bytearray()
        def sendall(self, data):
            self.sent.extend(data)

    gate = S3FaultGate()
    gate.arm("GET", after_bytes=1024)
    sock = FakeSocket()
    relay = _GetResponseBodyRelay(sock, 1024, gate)
    head = b"HTTP/1.1 200 OK\r\nContent-Length: 8192\r\n\r\n"
    assert not relay.feed(head + b"a" * 8192)
    assert sock.sent == head + b"a" * 1024
    assert gate.snapshot().cut_bytes == 1024


def test_s3_get_headers_bounded_without_body_forwarding():
    class FakeSocket:
        def sendall(self, data):
            pytest.fail("Unexpected forwarding of incomplete S3 headers")

    gate = S3FaultGate()
    relay = _GetResponseBodyRelay(FakeSocket(), 1024, gate)
    assert relay.feed(b"HTTP/1.1 200 OK\r\n" + b"X-Pad: " + b"x" * 64000)
    with pytest.raises(ConnectionError, match="64 KiB"):
        relay.feed(b"x" * 4000)


def test_s3_proxy_cuts_put_inside_body_and_never_returns_200():
    with fake_s3() as upstream:
        with s3_fault_proxy(upstream) as (port, gate):
            gate.arm("PUT", after_bytes=65536)
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
            status = None
            try:
                connection.request("PUT", "/originals/sha", body=PAYLOAD,
                                   headers={"Content-Type": "application/octet-stream"})
                status = connection.getresponse().status
            except (http.client.HTTPException, OSError, ConnectionError):
                pass
            finally:
                connection.close()
            assert status != 200
            assert gate.fired.wait(timeout=2)
            assert gate.snapshot().cut_bytes == 65536


def test_s3_proxy_header_parser_preserves_body_and_close_is_explicit():
    left, right = socket.socketpair()
    try:
        left.sendall(b"PUT /bucket/sha HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                     b"Content-Length: 3\r\n\r\nabc")
        header, body, method = _read_headers(right)
        assert method == "PUT"
        assert body == b"abc"
        assert b"Connection: close\r\n" in header
    finally:
        left.close()
        right.close()


def test_s3_tcp_integration_requires_opt_in_for_exact_128mib():
    assert parse_args([]).size_mib == 4
    assert parse_args(["--full"]).size_mib == 128
    for args in (["--size-mib", "128"], ["--full", "--size-mib", "128"],
                 ["--size-mib", "17"], ["--size-mib", "0"]):
        with pytest.raises(SystemExit):
            parse_args(args)


def test_s3_tcp_fault_accepts_only_explicit_integrity_errors():
    assert_s3_failure(503, {"error": {"code": "ASSET_WRITE_UNCERTAIN"}},
                      code="ASSET_WRITE_UNCERTAIN")
    for status, code in ((200, "ASSET_WRITE_UNCERTAIN"),
                         (500, "ASSET_WRITE_UNCERTAIN"),
                         (503, "OTHER")):
        with pytest.raises(RuntimeError):
            assert_s3_failure(status, {"error": {"code": code}},
                              code="ASSET_WRITE_UNCERTAIN")


def test_s3_tcp_runner_refuses_to_print_pass_before_cleanup():
    source = (Path(__file__).resolve().parents[3] /
              "scripts/run_stage3_i_s3_tcp_live.py").read_text(encoding="utf-8")
    assert "cleanup_ok = passed and backend_stopped and container_stopped and temp_cleaned" in source
    assert "if cleanup_ok:" in source
    assert '"target_4vcpu_8gib_ssd_attested": False' in source
    assert 'env["S3_ENDPOINT_URL"]' not in source or "s3_fault_proxy" in source


@pytest.mark.parametrize("method,status", [("PUT", 200), ("DELETE", 204)])
def test_stage4_proxy_drops_success_after_real_upstream_write(method, status):
    stored = {}
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *_args):
            pass
        def do_PUT(self):
            stored[self.path] = self.rfile.read(int(self.headers["Content-Length"]))
            self.finish_response(200)
        def do_DELETE(self):
            stored.pop(self.path, None)
            self.finish_response(204)
        def finish_response(self, code):
            self.send_response(code)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    path = "/bucket/records/annotation_sets/one.json"
    stored[path] = b"old"
    try:
        with s3_fault_proxy(upstream.server_address[1]) as (port, gate):
            gate.arm_after_commit(method, path_contains="records/annotation_sets/")
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
            try:
                conn.request(method, path, body=b"new" if method == "PUT" else None)
                with pytest.raises((http.client.HTTPException, OSError)):
                    conn.getresponse()
            finally:
                conn.close()
            assert gate.fired.wait(2)
            assert gate.snapshot().cut_count == 1
            assert stored.get(path) == (b"new" if method == "PUT" else None)
    finally:
        upstream.shutdown()
        upstream.server_close()
        thread.join(3)


def test_stage4_response_gate_forwards_interim_and_non_success():
    from scripts.stage3_i_s3_tcp_proxy import _CommittedResponseRelay
    class Sink:
        def __init__(self):
            self.data = bytearray()
        def sendall(self, data):
            self.data.extend(data)
    gate = S3FaultGate()
    gate.arm_after_commit("PUT", path_contains="records/annotation_sets/")
    sink = Sink()
    relay = _CommittedResponseRelay(sink, gate)
    interim = b"HTTP/1.1 100 Continue\r\n\r\n"
    assert relay.feed(interim + b"HTTP/1.1 20")
    assert not relay.feed(b"0 OK\r\nContent-Length: 0\r\n\r\n")
    assert bytes(sink.data) == interim
    assert gate.fired.is_set()
    gate.arm_after_commit("DELETE", path_contains="records/annotation_sets/")
    sink = Sink()
    relay = _CommittedResponseRelay(sink, gate)
    error = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 1\r\n\r\nx"
    assert relay.feed(error)
    assert bytes(sink.data) == error and not gate.fired.is_set()

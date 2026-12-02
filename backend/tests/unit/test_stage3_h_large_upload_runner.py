"""NFR-05 large-upload generator/stream/guard tests (no live backend)."""
from __future__ import annotations

import hashlib
import io
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from run_stage3_large_upload import args_for, post_file, write_rgb_tiff


def test_tiff_is_valid_exact_size_deterministic_and_decodable(tmp_path):
    path = tmp_path / "sample.tif"
    digest, width, height = write_rgb_tiff(path, size_mib=1, seed=54)
    assert path.stat().st_size == 1024 * 1024
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    assert width * height < 80_000_000
    with Image.open(path) as im:
        assert im.format == "TIFF" and im.mode == "RGB"
        assert im.size == (width, height)
        im.load()
    other = tmp_path / "other.tif"
    assert write_rgb_tiff(other, size_mib=1, seed=54)[0] == digest
    third = tmp_path / "third.tif"
    assert write_rgb_tiff(third, size_mib=1, seed=55)[0] != digest


def test_full_opt_in_and_smoke_size_limits():
    assert args_for([]).size_mib == 4
    assert args_for(["--full"]).size_mib == 128
    assert args_for(["--size-mib", "8"]).size_mib == 8
    medium = args_for(["--profile", "--size-mib", "64"])
    assert medium.size_mib == 64 and medium.profile and not medium.full
    for value in (["--size-mib", "128"], ["--size-mib", "0"],
                  ["--full", "--size-mib", "128"],
                  ["--profile"], ["--size-mib", "64"],
                  ["--profile", "--size-mib", "128"],
                  ["--full", "--profile"]):
        with pytest.raises(SystemExit):
            args_for(value)


def test_streaming_multipart_length_and_extra_byte(monkeypatch, tmp_path):
    import json
    src = tmp_path / "source.tif"
    write_rgb_tiff(src, size_mib=1, seed=4)
    calls = []

    class Reply:
        status = 413
        def read(self, count):
            return json.dumps({"error": {"code": "IMAGE_TOO_LARGE"}}).encode()

    class Connection:
        def __init__(self):
            self.length = None
            self.sent = 0
            self.max_chunk = 0

        def putrequest(self, method, path):
            assert method == "POST" and path.startswith("/api/v1/projects/")
        def putheader(self, name, value):
            if name == "Content-Length":
                self.length = int(value)
            assert name != "Content-Type" or "multipart/form-data" in value
        def endheaders(self):
            pass
        def send(self, value):
            self.sent += len(value)
            self.max_chunk = max(self.max_chunk, len(value))
        def getresponse(self):
            calls.append(self)
            return Reply()
        def close(self):
            pass

    monkeypatch.setattr("run_stage3_large_upload._connection",
                        lambda *_args: Connection())
    status, payload = post_file("http://127.0.0.1:9999", "private", "project",
                                src, extra=b"\x00")
    assert status == 413 and payload["error"]["code"] == "IMAGE_TOO_LARGE"
    assert calls[0].sent == calls[0].length
    assert calls[0].max_chunk <= 1024 * 1024


def test_connection_rejects_external_hosts():
    from run_stage3_large_upload import _connection
    for base in ("http://example.com:9000", "https://127.0.0.1:9000",
                 "http://user:pass@127.0.0.1:9000"):
        with pytest.raises(ValueError):
            _connection(base)


def test_smoke_backend_enforces_selected_size_not_global_default(tmp_path):
    """Real FastAPI/SQLite exercises TIFF 1 MiB and +1-byte rejection."""
    from tests.integration.test_asset_api import make_client, new_project, upload
    source = tmp_path / "test-boundary.tif"
    checksum, width, height = write_rgb_tiff(source, size_mib=1, seed=10)
    data = source.read_bytes()
    with make_client(tmp_path, max_upload_bytes=len(data)) as client:
        project = new_project(client, "stage3-h-smoke-boundary")
        accepted = upload(client, project, data, filename="boundary.tif", mime="image/tiff")
        assert accepted.status_code == 201, accepted.text
        assert accepted.json()["asset"]["sha256"] == checksum
        assert accepted.json()["asset"]["width"] == width
        rejected = upload(client, project, data + b"\x00", filename="boundary.tif", mime="image/tiff")
        assert rejected.status_code == 413, rejected.text
        assert rejected.json()["error"]["code"] == "IMAGE_TOO_LARGE"
        page = client.get("/api/v1/assets?limit=50", headers={"Authorization":
                           "Bearer test-token-change-me-123"})
        assert page.status_code == 200 and page.json()["total"] == 1

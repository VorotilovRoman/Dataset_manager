"""Unit safeguards for Stage 3-H isolated load generator (no live DB)."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest
from PIL import Image
from io import BytesIO

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from run_stage3_load import clean_test_directory, image_bytes, parse_args, percentile


def test_percentile_nearest_rank_and_empty_rejected():
    assert percentile([50, 10, 30, 20, 40], 50) == 30
    assert percentile([50, 10, 30, 20, 40], 95) == 50
    with pytest.raises(ValueError):
        percentile([], 95)


def test_reproducible_unique_real_png_in_size_band():
    one = image_bytes(42, 0, 1)
    assert one == image_bytes(42, 0, 1)
    assert one != image_bytes(42, 1, 1)
    assert 1024 * 1024 <= len(one) <= 10 * 1024 * 1024
    with Image.open(BytesIO(one)) as image:
        image.verify()
    with pytest.raises(ValueError):
        image_bytes(42, 0, 11)


def test_full_workload_opt_in_and_minimum_measures():
    smoke = parse_args([])
    assert smoke.count == smoke.iterations == 5 and not smoke.full
    full = parse_args(["--full"])
    assert full.count == 1000 and full.iterations == 30
    with pytest.raises(SystemExit):
        parse_args(["--count", "1000"])
    with pytest.raises(SystemExit):
        parse_args(["--full", "--iterations", "29"])


def test_cleanup_only_own_disposable_temp_directory(tmp_path):
    other = tmp_path / "idm-stage3-h-load-not-in-system-temp"
    other.mkdir()
    with pytest.raises(ValueError):
        clean_test_directory(other)
    assert other.exists()
    with tempfile.TemporaryDirectory(prefix="idm-stage3-h-load-", ignore_cleanup_errors=True) as p:
        ours = Path(p).resolve()
        (ours / "dummy").write_text("test")
        assert clean_test_directory(ours, attempts=1)
        assert not ours.exists()

def test_transport_error_diagnostics_do_not_leak_token(monkeypatch):
    from urllib.error import URLError
    from run_stage3_load import request

    def broken(*_args, **_kwargs):
        raise URLError(ConnectionResetError(10054, "user-sensitive-details"))

    monkeypatch.setattr("run_stage3_load.urlopen", broken)
    with pytest.raises(RuntimeError) as failure:
        request("http://127.0.0.1:12345", "secret-bearer",
                "/api/v1/assets?filter=hidden", method="GET")
    text = str(failure.value)
    assert "GET /api/v1/assets" in text
    assert "ConnectionResetError" in text
    assert "secret-bearer" not in text
    assert "user-sensitive-details" not in text
    assert "filter=hidden" not in text


def test_progress_identifies_first_failing_upload(monkeypatch):
    import hashlib
    from run_stage3_load import run_load

    monkeypatch.setattr("run_stage3_load.image_bytes",
                        lambda *_args: b"dummy source")
    hits = []

    def fake_upload(_base, _token, _project, index, original):
        hits.append(index)
        if index == 1:
            raise RuntimeError("simulated disconnect")
        return {"asset": {"id": "unique-0",
                           "sha256": hashlib.sha256(original).hexdigest(),
                           "byte_size": len(original)},
                "asset_created": True, "link_created": True}

    monkeypatch.setattr("run_stage3_load.upload_png", fake_upload)
    progress = {"phase": "startup", "image_index": 0, "uploaded": 0}
    with pytest.raises(RuntimeError, match="simulated disconnect"):
        run_load("unused", "unused", "unused", count=10,
                 image_mib=1, iterations=5, seed=1, progress=progress)
    assert hits == [0, 1]
    assert progress == {"phase": "upload", "image_index": 2, "uploaded": 1}


def test_sqlite_size_counts_only_database_sidecars(tmp_path):
    from stage3_h_resources import sqlite_file_size
    db = tmp_path / "load.sqlite3"
    db.write_bytes(b"base")
    (tmp_path / "load.sqlite3-wal").write_bytes(b"wal")
    (tmp_path / "unrelated.txt").write_bytes(b"unrelated")
    assert sqlite_file_size(db) == 7


def test_process_resource_snapshot_is_nonnegative():
    import os
    from stage3_h_resources import read_process_resources

    assert read_process_resources(0) is None
    snapshot = read_process_resources(os.getpid())
    if sys.platform == "win32" or sys.platform.startswith("linux"):
        assert snapshot is not None
        assert snapshot["working_set_bytes"] > 0
        assert snapshot["peak_working_set_bytes"] >= snapshot["working_set_bytes"]
        assert snapshot["cpu_seconds"] >= 0.0
    else:
        assert snapshot is None


def test_direct_interpreter_command_preserves_venv_on_windows(tmp_path):
    from stage3_h_resources import python_process_invocation

    base = tmp_path / "real_python.exe"
    redirector = tmp_path / "venv_python.exe"
    base.write_bytes(b"stub")
    redirector.write_bytes(b"stub")
    original = {"PYTHONNOUSERSITE": "1", "API_TOKEN": "private-token"}
    executable, child_env = python_process_invocation(
        original, executable=str(redirector), base_executable=str(base),
        platform_name="win32",
    )
    assert executable == str(base)
    assert child_env["__PYVENV_LAUNCHER__"] == str(redirector)
    assert child_env["API_TOKEN"] == "private-token"
    assert "__PYVENV_LAUNCHER__" not in original
    normal, normal_env = python_process_invocation(
        original, executable=str(redirector), base_executable=str(base),
        platform_name="linux",
    )
    assert normal == str(redirector)
    assert normal_env == original


def test_child_pid_is_actual_python_interpreter():
    """Detect regressions to the Windows venv redirector's idle process."""
    import os
    import subprocess
    from stage3_h_resources import python_process_invocation

    executable, env = python_process_invocation(os.environ)
    proc = subprocess.Popen(
        [executable, "-c", "import os; print(os.getpid())"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
    )
    try:
        stdout, stderr = proc.communicate(timeout=15)
        assert proc.returncode == 0, stderr.decode(errors="replace")
        assert int(stdout.strip()) == proc.pid
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)



def test_provider_backend_tail_masks_ephemeral_pg_password_and_s3_keys(tmp_path, capsys):
    """Never echo generated Docker credentials even on failed NFR runs."""
    from run_stage3_load import print_sanitized_backend_tail

    logfile = tmp_path / "backend.log"
    logfile.write_text(
        "test-only postgresql://idm_ci:random-test-password@127.0.0.1 "
        "key=random-test-access secret=random-test-secret "
        "bearer=random-test-token",
        encoding="utf-8",
    )
    print_sanitized_backend_tail(
        logfile, "random-test-token", tmp_path,
        extra_secrets=("random-test-password", "random-test-access",
                       "random-test-secret"),
    )
    output = capsys.readouterr()
    for sensitive in (
        "random-test-token", "random-test-password",
        "random-test-access", "random-test-secret",
    ):
        assert sensitive not in output.err
    assert "[REDACTED]" in output.err

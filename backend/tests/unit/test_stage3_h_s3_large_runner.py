"""Stage 3-H real SILO/S3 large-file runner safety; Docker not needed."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from run_stage3_h_s3_large import parse_args, s3_counts

ROOT = Path(__file__).resolve().parents[3]


def test_s3_nfr05_sizes_default_smoke_and_explicit_full():
    smoke = parse_args([])
    assert not smoke.full and smoke.size_mib == 4
    full = parse_args(["--full"])
    assert full.full and full.size_mib == 128
    assert parse_args(["--size-mib", "16"]).size_mib == 16
    for bad in (
        ["--size-mib", "128"], ["--full", "--size-mib", "128"],
        ["--size-mib", "0"], ["--size-mib", "17"],
    ):
        with pytest.raises(SystemExit):
            parse_args(bad)


def test_s3_nfr05_refuses_wrong_or_nonempty_source(monkeypatch):
    status = {
        "provider": "s3-compatible", "mode": "s3", "state": "ready",
        "records_count": 3, "blobs_count": 2,
        "details": {
            "bucket": "idm-stage3-h-silo-123456789abc",
            "prefix": "idm/stage3h/" + "a" * 32,
        },
    }
    monkeypatch.setattr(
        "run_stage3_h_s3_large.json_request", lambda *_args: status.copy())
    prefix = status["details"]["prefix"]
    bucket = status["details"]["bucket"]
    assert s3_counts("http://127.0.0.1:1", "token", bucket, prefix) == (3, 2)
    with pytest.raises(RuntimeError, match="non-disposable"):
        s3_counts("http://127.0.0.1:1", "token", "production", prefix)
    status["records_count"] = "3"
    with pytest.raises(RuntimeError, match="Malformed"):
        s3_counts("http://127.0.0.1:1", "token", bucket, prefix)


def test_s3_nfr05_wrapper_guards_actual_script_and_modes():
    cmd = ROOT / "scripts" / "test_stage3_h_s3_large.cmd"
    runner = ROOT / "scripts" / "run_stage3_h_s3_large.py"
    assert runner.is_file()
    body = cmd.read_text(encoding="utf-8")
    assert 'if not exist "scripts\\run_stage3_h_s3_large.py"' in body
    assert "scripts\\run_stage3_h_s3_large.py --full" in body
    assert "scripts\\run_stage3_h_s3_large.py\n" in body
    assert "scripts\\test_stage3_minio.cmd" in body
    assert "if errorlevel 1 exit /b 1" in body

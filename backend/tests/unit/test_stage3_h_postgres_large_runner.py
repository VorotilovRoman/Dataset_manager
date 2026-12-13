"""NFR-05 PostgreSQL17 large TIFF runner safety checks; no Docker needed."""
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from run_stage3_h_postgres_large import (
    COUNT_SQL, parse_args, resource_summary, sql_counts,
    validate_oversize_response,
)

ROOT = Path(__file__).resolve().parents[3]


def test_pg_nfr05_opt_in_full_and_sizes():
    default = parse_args([])
    assert default.size_mib == 4 and not default.full
    full = parse_args(["--full"])
    assert full.size_mib == 128 and full.full
    assert parse_args(["--size-mib", "16"]).size_mib == 16
    for tokens in (
        ["--size-mib", "128"],
        ["--size-mib", "0"],
        ["--size-mib", "17"],
        ["--full", "--size-mib", "128"],
    ):
        with pytest.raises(SystemExit):
            parse_args(tokens)


def test_pg_nfr05_one_byte_rejection_is_strict():
    validate_oversize_response(413, {"error": {"code": "IMAGE_TOO_LARGE"}})
    for status, payload in (
        (200, {"error": {"code": "IMAGE_TOO_LARGE"}}),
        (413, {"error": {"code": "OTHER"}}),
        (500, {"error": {"code": "INTERNAL"}}),
    ):
        with pytest.raises(RuntimeError, match="Expected 413"):
            validate_oversize_response(status, payload)


def test_pg_nfr05_read_only_sql_counts_and_invalid_results(monkeypatch):
    import run_stage3_h_postgres_large as runner
    calls = []

    def fake_docker(_cli, *arguments, **kwargs):
        calls.append(arguments)
        return subprocess.CompletedProcess(
            ["docker", *arguments], 0, "1|1|1|1|2\n", "")

    monkeypatch.setattr(runner.pg, "_docker", fake_docker)
    assert sql_counts("docker", "disposable",) == (1, 1, 1, 1, 2)
    assert "INSERT" not in COUNT_SQL.upper()
    assert "DELETE" not in COUNT_SQL.upper()
    assert "UPDATE" not in COUNT_SQL.upper()
    assert calls[0][:3] == ("exec", "disposable", "psql")
    assert calls[0][-1] == COUNT_SQL


def test_pg_nfr05_resource_gate_needs_actual_cpu_and_peak():
    baseline = {
        "working_set_bytes": 64 * 1024 * 1024,
        "peak_working_set_bytes": 64 * 1024 * 1024,
        "cpu_seconds": 1,
    }
    after_post = {**baseline, "peak_working_set_bytes": 128 * 1024 * 1024,
                  "cpu_seconds": 4}
    before_get = {**after_post, "cpu_seconds": 6}
    after_get = {**before_get, "cpu_seconds": 8,
                 "working_set_bytes": 80 * 1024 * 1024}
    summary = resource_summary(
        baseline, after_post, before_get, after_get, require=True)
    assert summary["available"]
    assert summary["peak_after_post_mib"] == 128
    assert summary["download_added_to_lifetime_peak_mib"] == 0
    with pytest.raises(RuntimeError, match="CPU/RSS"):
        resource_summary(baseline, baseline, baseline, baseline, require=True)


def test_pg_nfr05_wrapper_path_arguments_and_fail_closed():
    script = ROOT / "scripts" / "test_stage3_h_postgres_large.cmd"
    entrypoint = ROOT / "scripts" / "run_stage3_h_postgres_large.py"
    assert entrypoint.is_file()
    body = script.read_text(encoding="utf-8")
    assert "if not exist \"scripts\\run_stage3_h_postgres_large.py\"" in body
    assert "scripts\\run_stage3_h_postgres_large.py --full" in body
    assert "scripts\\run_stage3_h_postgres_large.py\n" in body
    assert "if errorlevel 1 exit /b 1" in body
    assert "call scripts\\test_stage3_postgres.cmd" in body

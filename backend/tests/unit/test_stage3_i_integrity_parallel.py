"""Stage 3-I larger Windows package: verify fail-fast SQL/S3/parallel runner.

No external services are started in these contract checks.
"""
from __future__ import annotations

from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"


def test_integrity_matrix_checks_sql_s3_live_recovery_parallel_and_backend() -> None:
    source = (SCRIPTS / "test_stage3_i_integrity_parallel.cmd").read_text(
        encoding="utf-8").lower()
    commands = [
        "test_stage3_sql.cmd",
        "test_stage3_s3.cmd",
        "test_stage3_postgres.cmd",
        "test_stage3_minio.cmd",
        "test_stage3_i_parallel_three_providers.cmd",
        "test_backend.cmd",
    ]
    offsets = [source.index(item) for item in commands]
    assert offsets == sorted(offsets)
    assert source.count("if errorlevel 1 exit /b 1") >= 8
    assert "-m scripts.stage3_docker_preflight" in source
    assert "git rev-parse head" in source and "git status --porcelain" in source
    for forbidden in ("docker system prune", "docker volume rm",
                      "github actions", "git switch master", "compose down -v"):
        assert forbidden not in source


def test_parallel_runner_never_claims_target_4cpu_8gb_or_hides_cleanup() -> None:
    code = (SCRIPTS / "run_stage3_i_parallel_nfr.py").read_text(
        encoding="utf-8").lower()
    wrapper = (SCRIPTS / "test_stage3_i_parallel_three_providers.cmd").read_text(
        encoding="utf-8").lower()
    assert "target_4vcpu_8gib_ssd_attested" in code
    assert '"target_4vcpu_8gib_ssd_attested": false' in code
    assert "cleanup_ok = passed and backend_stopped and provider_stopped and directory_cleaned" in code
    assert "if cleanup_ok:" in code
    assert "--full" in wrapper
    for required in ("--provider sqlite", "--provider postgres", "--provider s3"):
        assert required in wrapper
    assert "4vcpu/8gib/ssd target environment not certified" in wrapper


def test_integrity_matrix_full_is_explicit_and_does_not_repeat_gui() -> None:
    script = (SCRIPTS / "test_stage3_i_integrity_parallel.cmd").read_text(
        encoding="utf-8").lower()
    assert 'if /i "%~1"=="--full"' in script
    assert "test_stage3_i_parallel_three_providers.cmd --full" in script
    assert "test_stage3_qt_three_providers.cmd" not in script
    assert "test_stage3_react_three_providers.cmd" not in script
    assert "128mib" in script

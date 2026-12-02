"""Static fail-closed contract checks for the opt-in Windows Stage 3-I matrix.

These do NOT start Docker, mutate storage, or execute expensive workloads.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"


def test_extended_matrix_runs_all_live_providers_both_guis_and_backend() -> None:
    text = (SCRIPTS / "test_stage3_i_extended_matrix.cmd").read_text(
        encoding="utf-8",
    ).lower()
    for required in (
        "test_stage3_tcp_abort_three_providers.cmd",
        "test_stage3_qt_three_providers.cmd",
        "test_stage3_react_three_providers.cmd",
        "test_backend.cmd",
        "if errorlevel 1 exit /b 1",
        "stage3_docker_preflight",
    ):
        assert required in text
    assert text.index("test_stage3_tcp_abort_three_providers.cmd") < text.index(
        "test_stage3_qt_three_providers.cmd"
    )
    assert text.index("test_stage3_qt_three_providers.cmd") < text.index(
        "test_stage3_react_three_providers.cmd"
    )


def test_extended_matrix_128mib_is_opt_in_and_all_provider_specific() -> None:
    text = (SCRIPTS / "test_stage3_i_extended_matrix.cmd").read_text(
        encoding="utf-8",
    ).lower()
    gate = 'if /i "%~1"=="--full" ('
    assert text.count(gate) == 1
    full = text[text.index(gate):]
    for required in (
        "test_stage3_h_http_faults.cmd --full",
        "test_stage3_h_large_upload.cmd --full",
        "test_stage3_h_postgres_large.cmd --full",
        "test_stage3_h_s3_large.cmd --full",
        "does not certify concurrent 128mib",
    ):
        assert required in full
    assert not any(term in text for term in (
        "docker system prune", "docker volume rm",
        "git switch master", "docker-compose down -v",
    ))


def test_extended_matrix_offers_explicit_non_docker_local_mode() -> None:
    text = (SCRIPTS / "test_stage3_i_extended_matrix.cmd").read_text(
        encoding="utf-8",
    ).lower()
    assert 'if /i "%~1"=="--local" goto local_matrix' in text
    assert ":local_matrix" in text
    local = text.split(":local_matrix\n", 1)[1]
    for expected in (
        "test_stage3_tcp_abort_sqlite.cmd",
        "test_stage3_qt.cmd",
        "test_stage3_react_browser.cmd",
        "test_backend.cmd",
        "pg17/silo and full nfr not run",
    ):
        assert expected in local
    assert "test_stage3_tcp_abort_three_providers.cmd" not in local
    assert "test_stage3_h_postgres_large.cmd" not in local
    assert "test_stage3_h_s3_large.cmd" not in local


def test_extended_matrix_docker_preflight_is_fail_closed_and_no_findstr_pipe() -> None:
    text = (SCRIPTS / "test_stage3_i_extended_matrix.cmd").read_text(
        encoding="utf-8",
    ).lower()
    assert '" .venv' not in text
    assert '"{{.ostype}}" 2>nul | findstr' not in text
    assert '-m scripts.stage3_docker_preflight' in text
    assert "if errorlevel 1 (" in text
    assert "no provider e2e ran" in text
    # Real provider suite must run only after verified preflight.
    assert text.index("-m scripts.stage3_docker_preflight") < text.index(
        "call scripts\\test_stage3_tcp_abort_three_providers.cmd"
    )


def test_extended_matrix_runs_fast_http_regression_before_expensive_tcp() -> None:
    text = (SCRIPTS / "test_stage3_i_extended_matrix.cmd").read_text(
        encoding="utf-8",
    ).lower()
    prerequisite = r'frontend_2\tests\test_assets_api.py -q'
    assert text.count(prerequisite) == 2
    first = text.index(prerequisite)
    assert first < text.index("test_stage3_tcp_abort_three_providers.cmd")
    local = text.split("\n:local_matrix\n", 1)[1]
    assert prerequisite in local
    assert local.index(prerequisite) < local.index("test_stage3_tcp_abort_sqlite.cmd")

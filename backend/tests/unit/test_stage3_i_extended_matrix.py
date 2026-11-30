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
        "docker info",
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

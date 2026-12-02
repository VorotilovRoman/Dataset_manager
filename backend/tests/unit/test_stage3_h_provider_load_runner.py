"""Stage 3-H provider load runner unit contracts; no Docker required."""
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from run_stage3_h_provider_load import (
    configure_provider_env, parse_args, verify_empty_provider,
)


def test_isolated_postgres_smoke_and_full_are_explicit():
    smoke = parse_args(["--provider", "postgres"])
    assert (smoke.count, smoke.image_mib, smoke.iterations) == (5, 1, 5)
    assert not smoke.full and not smoke.annotations
    full = parse_args(["--provider", "postgres", "--full"])
    assert (full.count, full.iterations) == (1000, 30)
    assert full.full and not full.annotations
    annotated = parse_args(["--provider", "postgres", "--full", "--annotations"])
    assert annotated.full and annotated.annotations
    assert (annotated.count, annotated.iterations) == (1000, 30)


def test_s3_uses_same_nfr_samples_and_rejects_implicit_heavy_work():
    args = parse_args(["--provider", "s3", "--full"])
    assert (args.count, args.iterations, args.image_mib) == (1000, 30, 1)
    assert not args.annotations
    assert parse_args(["--provider", "s3", "--full", "--annotations"]).annotations
    for bad in (
        ["--provider", "s3", "--count", "1000"],
        ["--provider", "postgres", "--iterations", "30"],
        ["--provider", "s3", "--full", "--count", "20"],
        ["--provider", "postgres", "--full", "--iterations", "5"],
        ["--provider", "s3", "--image-mib", "11"],
    ):
        with pytest.raises(SystemExit):
            parse_args(bad)


def test_attestation_rejects_wrong_or_nonempty_provider(monkeypatch):
    status = {
        "mode": "sql", "provider": "postgresql", "state": "ready",
        "records_count": 0, "blobs_count": 0,
    }
    monkeypatch.setattr(
        "run_stage3_h_provider_load.json_request", lambda *_: status.copy())
    verify_empty_provider("http://127.0.0.1:1234", "token", "postgres")
    with pytest.raises(RuntimeError, match="unexpected or nonempty"):
        verify_empty_provider("http://127.0.0.1:1234", "token", "s3")
    status["records_count"] = 1
    with pytest.raises(RuntimeError, match="unexpected or nonempty"):
        verify_empty_provider("http://127.0.0.1:1234", "token", "postgres")


def test_s3_attestation_requires_exact_disposable_bucket_and_prefix(monkeypatch):
    status = {
        "mode": "s3", "provider": "s3-compatible", "state": "ready",
        "records_count": 0, "blobs_count": 0,
        "details": {
            "bucket": "idm-stage3-h-silo-123456789abc",
            "prefix": "idm/stage3h/" + "a" * 32,
        },
    }
    monkeypatch.setattr(
        "run_stage3_h_provider_load.json_request", lambda *_: status.copy())
    verify_empty_provider("http://127.0.0.1:1234", "token", "s3",
                          bucket=status["details"]["bucket"],
                          prefix=status["details"]["prefix"])
    with pytest.raises(RuntimeError, match="mismatched"):
        verify_empty_provider("http://127.0.0.1:1234", "token", "s3",
                              bucket="other", prefix=status["details"]["prefix"])


def test_provider_env_is_loopback_and_refuses_non_disposable_s3(tmp_path):
    db = tmp_path / "nonexistent.sqlite3"
    base = dict(
        db=db, token="test-token-at-least-12", api_port=29876,
        store_port=29877, password="temporary", access="idm3_ephemeral",
        secret="ephemeral-secret", bucket="idm-stage3-h-silo-123456789abc",
        prefix="idm/stage3h/" + "a" * 32,
    )
    pg = configure_provider_env("postgres", **base)
    assert pg["DATABASE_URL"].endswith(
        "@127.0.0.1:29877/idm_stage1_ci")
    assert pg["STORAGE_MODE"] == "sql"
    s3 = configure_provider_env("s3", **base)
    assert s3["STORAGE_MODE"] == "s3"
    assert s3["S3_ENDPOINT_URL"] == "http://127.0.0.1:29877"
    assert "should-not-connect" not in s3["DATABASE_URL"]
    assert "127.0.0.1:1" in s3["DATABASE_URL"]
    with pytest.raises(ValueError):
        configure_provider_env("s3", **{**base, "bucket": "production"})
    with pytest.raises(ValueError):
        configure_provider_env("s3", **{**base, "store_port": 0})



def test_docker_load_only_uses_disposable_names_and_loopback_ports(monkeypatch):
    import subprocess
    from run_stage3_h_provider_load import start_container

    commands = []

    def fake_docker(command, *args, **kwargs):
        assert command == "docker"
        commands.append(args)
        return subprocess.CompletedProcess(
            ["docker", *args], 0,
            "a" * 64 + "\n", "",
        )

    monkeypatch.setattr("run_stage3_h_provider_load.pg_runner._docker",
                        fake_docker)
    first = start_container(
        "docker", "postgres", "idm-stage3-h-pg-123456789abc",
        "ephemeral", "unused", "unused",
    )
    assert first == "a" * 64
    assert "127.0.0.1::5432" in commands[0]
    assert "--rm" in commands[0] and "-v" not in commands[0]
    second = start_container(
        "docker", "s3", "idm-stage3-h-silo-123456789abc",
        "unused", "ephemeral-access", "ephemeral-secret",
    )
    assert second == "a" * 64
    assert "127.0.0.1::9000" in commands[1]
    assert "--rm" in commands[1] and "--volume" not in commands[1]
    with pytest.raises(ValueError, match="non-disposable"):
        start_container("docker", "postgres", "developer-postgres",
                        "secret", "key", "secret")
    with pytest.raises(ValueError, match="non-disposable"):
        start_container("docker", "sqlite", "idm-stage3-h-pg-123456789abc",
                        "secret", "key", "secret")
    assert len(commands) == 2



@pytest.mark.parametrize("name,provider", [
    ("test_stage3_h_postgres_load.cmd", "postgres"),
    ("test_stage3_h_s3_load.cmd", "s3"),
])
def test_windows_load_wrappers_run_existing_python_file(name, provider):
    """Prevent typo regression: .cmd smoke/full must call a real entrypoint."""
    import re

    script = ROOT / "scripts" / name
    content = script.read_text(encoding="utf-8")
    runner = ROOT / "scripts" / "run_stage3_h_provider_load.py"
    assert runner.is_file(), "Python runner must exist in the checkout"
    # Only the actual commands (not echo/comments/file existence guard).
    matches = re.findall(
        r'^  "\.venv\\Scripts\\python\.exe" scripts\\([-\w]+\.py)'
        r' --provider (postgres|s3)( --full)?( %ANNOTATION_LOAD%)?
        content,
        flags=re.MULTILINE,
    )
    assert matches == [
        ("run_stage3_h_provider_load.py", provider, " --full", " %ANNOTATION_LOAD%"),
        ("run_stage3_h_provider_load.py", provider, "", ""),
    ]
    assert 'if not exist "scripts\\run_stage3_h_provider_load.py"' in content
    assert "run_stage3_provider_load.py" not in content
    # The flag is opt-in, not inherited from the caller's environment.
    assert 'set "ANNOTATION_LOAD="' in content
    assert 'if /i "%~2"=="--annotations" set "ANNOTATION_LOAD=--annotations"' in content
    assert 'if not "%~2"=="" if not defined ANNOTATION_LOAD exit /b 2' in content
    assert 'if defined ANNOTATION_LOAD if /i not "%~1"=="--full" exit /b 2' in content
    assert 'if not "%~3"=="" exit /b 2' in content
,
        content,
        flags=re.MULTILINE,
    )
    assert matches == [
        ("run_stage3_h_provider_load.py", provider, " --full"),
        ("run_stage3_h_provider_load.py", provider, ""),
    ]
    assert 'if not exist "scripts\\run_stage3_h_provider_load.py"' in content
    assert "run_stage3_provider_load.py" not in content

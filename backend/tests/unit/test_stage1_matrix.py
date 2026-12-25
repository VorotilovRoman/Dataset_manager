"""Offline safety invariants for the disposable three-profile acceptance runner."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))
import test_stage1_matrix as matrix  # noqa: E402


@pytest.mark.parametrize('profile,expected', [
    ('sqlite', {'backend-sqlite', 'frontend-sqlite'}),
    ('postgres', {'postgres', 'backend-postgres', 'frontend-postgres'}),
    ('s3', {'minio', 'backend-s3', 'frontend-s3'}),
])
def test_profile_contains_only_its_own_services(profile, expected):
    matrix.check_services(expected, profile)
    with pytest.raises(RuntimeError, match='isolation failed'):
        matrix.check_services(expected | {'unrelated'}, profile)


def test_s3_and_sql_dependencies_cannot_be_combined():
    with pytest.raises(RuntimeError, match='isolation failed'):
        matrix.check_services({'backend-s3', 'frontend-s3', 'minio', 'postgres'}, 's3')
    with pytest.raises(RuntimeError, match='isolation failed'):
        matrix.check_services({'backend-postgres', 'frontend-postgres', 'postgres', 'minio'}, 'postgres')


def test_compose_environment_port_rewrites_and_no_project_env_mutation(tmp_path):
    ports = {'backend': 18001, 'frontend': 15174, 's3': 19002, 'console': 19003}
    content = matrix.make_env('postgres', ports, 'test-token-from-setup-123', 'pg-secret', 's3-secret')
    assert content['IDM_COMPOSE_BACKEND_PORT'] == '18001'
    assert content['IDM_COMPOSE_FRONTEND_PORT'] == '15174'
    assert content['IDM_COMPOSE_S3_PORT'] == '19002'
    assert content['DATABASE_URL'] == 'postgresql+psycopg://idm:pg-secret@postgres:5432/idm'
    assert 'STORAGE_MODE' not in content
    assert '127.0.0.1' not in content['DATABASE_URL']


def test_compose_base_only_points_at_isolated_test_project(tmp_path):
    project = 'idm-stage1-abcd1234'
    cmd = matrix.compose_base(project, tmp_path / 'compose.env', 's3')
    assert cmd[0:2] == ['docker', 'compose']
    assert '--project-name' in cmd and project in cmd
    assert '--env-file' in cmd and '--profile' in cmd
    assert 's3-minio' in cmd


def test_available_ports_are_distinct():
    used: set[int] = set()
    first = matrix.available_port(used)
    second = matrix.available_port(used)
    assert first != second
    assert first in used and second in used



def test_seed_cli_json_parser_ignores_compose_output():
    import json
    import stage2_seed_matrix

    report = {
        "status": "ok", "mode": "dry-run", "provider": "sqlite",
        "namespace": "stage2-demo", "projects_requested": 10,
        "create": {"domains": 3, "projects": 10, "classes": 30},
        "skip": {"domains": 0, "projects": 0, "classes": 0},
        "conflicts": [], "conflict_count": 0,
    }
    raw = "Docker Compose: container created\n" + json.dumps(
        report, indent=2, ensure_ascii=False,
    ) + "\nDocker Compose: container removed"
    assert stage2_seed_matrix._json_from_cli(raw) == report
    stage2_seed_matrix.verify_seed_report(
        report, provider="sqlite", mode="dry-run", status="ok",
        create=report["create"], skip=report["skip"],
    )


def test_seed_report_rejects_incorrect_provider_or_counts():
    import stage2_seed_matrix

    empty = {"domains": 0, "projects": 0, "classes": 0}
    report = {
        "status": "ok", "mode": "dry-run", "provider": "sqlite",
        "create": empty, "skip": empty, "conflict_count": 0,
    }
    with pytest.raises(RuntimeError, match="Incorrect seed report"):
        stage2_seed_matrix.verify_seed_report(
            report, provider="postgresql", mode="dry-run", status="ok",
            create=empty, skip=empty,
        )


def test_clean_compose_build_is_not_repeated(monkeypatch):
    calls = []
    monkeypatch.setattr(matrix, "run", lambda command, env: calls.append((command, env)))
    base = ["docker", "compose"]
    assert matrix.prepare_images(base, {}, "s3") == "--build"
    assert not calls
    assert matrix.prepare_images(base, {"IDM_MASTER_CLEAN_BUILD": "1"}, "s3") == "--no-build"
    assert [cmd for cmd, _ in calls] == [
        base + ["build", "--no-cache", "--pull", service]
        for service in ("backend-s3", "frontend-s3")
    ]
    assert all(env["BUILDKIT_PROGRESS"] == "plain" for _, env in calls)


def test_build_failure_never_starts_containers(monkeypatch, capsys):
    calls = []

    def command(argv, **kwargs):
        calls.append(argv)
        if "build" in argv:
            raise matrix.subprocess.CalledProcessError(1, argv)
        return matrix.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(matrix, "run", command)
    monkeypatch.setenv("IDM_MASTER_CLEAN_BUILD", "1")
    with pytest.raises(matrix.subprocess.CalledProcessError):
        matrix.exercise_profile("s3", browser=True, desktop=True, seed=True, timeout=1)
    assert len(calls) == 2 and "build" in calls[-1]
    assert not any("up" in argv or "down" in argv for argv in calls)
    assert "CLEAN BUILD PASS" not in capsys.readouterr().out

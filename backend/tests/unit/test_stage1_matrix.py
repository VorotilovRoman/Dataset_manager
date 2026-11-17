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

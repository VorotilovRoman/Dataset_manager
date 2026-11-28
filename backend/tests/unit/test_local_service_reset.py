"""No real data is deleted by these local reset safety unit tests."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import reset_local_storage as reset  # noqa: E402


def profiles() -> dict:
    return {
        "sqlite": {"database_url": "sqlite:///./data/idm.sqlite3"},
        "postgres": {"database_url": "postgresql+psycopg://idm:p@127.0.0.1:5433/idm",
                     "container": "idm-postgres", "image": "postgres:17-alpine",
                     "volume": "idm-postgres-data"},
        "s3": {"endpoint_url": "http://127.0.0.1:9000",
               "access_key": "idm-test", "secret_key": "unit-only",
               "bucket": "bucket", "container": "idm-minio",
               "image": "pgsty/silo:RELEASE.2026-11-12T00-00-00Z",
               "volume": "idm-minio-data"},
    }


def test_sqlite_preview_does_not_modify_file(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    db = folder / "idm.sqlite3"
    db.write_bytes(b"some user bytes")
    p = reset.preview("sqlite", tmp_path, profiles())
    assert p["exists"] and p["bytes"] == len(b"some user bytes")
    assert db.read_bytes() == b"some user bytes"


def test_sqlite_outside_data_and_symlink_refused(tmp_path):
    (tmp_path / "data").mkdir()
    bad = profiles()
    bad["sqlite"]["database_url"] = "sqlite:///./../outside.db"
    with pytest.raises(reset.ResetRefused):
        reset.sqlite_file(tmp_path, bad)
    # Windows without Developer Mode / SeCreateSymbolicLinkPrivilege cannot
    # create a symlink. Simulate Path.is_symlink instead so the safety gate
    # remains covered on regular Windows CI and developer machines.
    outside = tmp_path / "keep.db"
    outside.touch()
    linked = tmp_path / "data" / "idm.sqlite3"
    original_is_symlink = Path.is_symlink

    def detect_link(path: Path) -> bool:
        return path == linked or original_is_symlink(path)

    with patch.object(Path, "is_symlink", detect_link):
        with pytest.raises(reset.ResetRefused, match="symlinked"):
            reset.sqlite_file(tmp_path, profiles())
    assert outside.exists()


def test_reset_requires_confirmation_even_with_apply(tmp_path, capsys):
    (tmp_path / "config").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "idm.sqlite3").write_bytes(b"do not delete")
    (tmp_path / "config" / "storage-profiles.local.json").write_text(
        json.dumps(profiles()), encoding="utf-8",
    )
    assert reset.main(["--root", str(tmp_path), "--mode", "sqlite"]) == 0
    assert (tmp_path / "data" / "idm.sqlite3").exists()
    assert reset.main(["--root", str(tmp_path), "--mode", "sqlite", "--apply"]) == 2
    assert (tmp_path / "data" / "idm.sqlite3").exists()
    assert "DRY RUN" in capsys.readouterr().out


def test_apply_refuses_if_backend_port_is_occupied(tmp_path):
    with patch.object(reset, "require_backend_stopped", side_effect=reset.ResetRefused("port 8000 occupied")):
        with pytest.raises(reset.ResetRefused):
            reset.apply("sqlite", tmp_path, profiles())


def test_docker_verify_exact_image_volume_and_local_port():
    record = {
        "Name": "/idm-postgres",
        "Config": {"Image": "postgres:17-alpine"},
        "Mounts": [{"Type": "volume", "Name": "idm-postgres-data",
                    "Destination": "/var/lib/postgresql/data"}],
        "HostConfig": {"PortBindings": {"5432/tcp": [
            {"HostIp": "127.0.0.1", "HostPort": "5433"},
        ]}},
        "State": {"Running": True},
    }
    def execute(args, **_):
        assert args[:3] == ["docker", "container", "inspect"]
        return SimpleNamespace(returncode=0, stdout=json.dumps([record]))
    with patch.object(reset.subprocess, "run", side_effect=execute):
        with patch.object(reset, "docker", return_value="idm-postgres"):
            target = reset.docker_target("postgres", profiles())
            assert target["running"] and target["volume"] == "idm-postgres-data"

    record["Config"]["Image"] = "postgres:latest"
    with patch.object(reset.subprocess, "run", side_effect=execute):
        with pytest.raises(reset.ResetRefused):
            reset.docker_target("postgres", profiles())


def test_docker_reset_never_targets_remote_or_custom_volume():
    altered = profiles()
    altered["postgres"]["volume"] = "important-production-volume"
    with pytest.raises(reset.ResetRefused):
        reset.docker_target("postgres", altered)
    altered = profiles()
    altered["s3"]["endpoint_url"] = "http://some.remote.server:9000"
    with pytest.raises(reset.ResetRefused):
        reset.docker_target("s3", altered)

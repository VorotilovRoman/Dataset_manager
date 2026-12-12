"""Preflight safety/portability tests without Docker or network access."""
import json
import subprocess
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core import preflight as pf

TOKEN = "unit-tests-preflight-token-12345"


def settings(**overrides):
    # The full master runner disables Docker management in its environment.
    overrides.setdefault("local_docker_autostart", True)
    overrides.setdefault("local_docker_autocreate", False)
    return Settings(_env_file=None, api_token=TOKEN, **overrides)


def local_profiles(tmp_path: Path):
    (tmp_path / "config").mkdir()
    sample = json.loads((Path(__file__).resolve().parents[3] / "config" / "storage-profiles.example.json").read_text())
    (tmp_path / "config" / "storage-profiles.local.json").write_text(json.dumps(sample))
    return sample


def s3_settings(**changes):
    base = dict(storage_mode="s3", database_url=None, s3_endpoint_url="http://127.0.0.1:9000",
                s3_bucket="image-dataset-manager", s3_access_key="idm-local",
                s3_secret_key="local-minio-password-2026")
    base.update(changes)
    return settings(**base)


def pg_settings(**changes):
    base = dict(storage_mode="sql", database_url="postgresql+psycopg://idm:idm-local-password@127.0.0.1:5433/idm")
    base.update(changes)
    return settings(**base)


def test_sqlite_no_docker_or_remote_probes(monkeypatch, tmp_path):
    monkeypatch.setattr(pf, "_docker", lambda *a, **k: pytest.fail("Docker used for SQLite"))
    monkeypatch.setattr(pf, "_probe_service", lambda *a, **k: pytest.fail("Network used for SQLite"))
    assert "no Docker" in pf.run_preflight(settings(storage_mode="sql", database_url="sqlite:///./x.db"), root=tmp_path)


def test_local_profiles_match_exact_active_provider(tmp_path):
    local_profiles(tmp_path)
    assert pf.find_local_service(pg_settings(), tmp_path).mode == "postgres"
    assert pf.find_local_service(s3_settings(), tmp_path).mode == "s3"
    assert pf.find_local_service(s3_settings(s3_secret_key="different"), tmp_path) is None
    assert pf.find_local_service(pg_settings(database_url="postgresql+psycopg://u:p@host.example:5432/idm"), tmp_path) is None
    assert pf.find_local_service(s3_settings(s3_endpoint_url="http://remote.example:9000"), tmp_path) is None


def test_reachable_remote_endpoint_never_invokes_docker(monkeypatch, tmp_path):
    local_profiles(tmp_path)
    conf = s3_settings(s3_endpoint_url="http://example.com:9000", startup_wait_seconds=1)
    monkeypatch.setattr(pf, "_probe_service", lambda _: (_ for _ in ()).throw(pf.ServiceUnavailable()))
    monkeypatch.setattr(pf, "_start_local_service", lambda *_: pytest.fail("remote Docker management"))
    count = iter([0.0, 1.5])
    monkeypatch.setattr(pf.time, "monotonic", lambda: next(count))
    with pytest.raises(pf.PreflightError, match="Remote|remote|does not match"):
        pf.run_preflight(conf, root=tmp_path)


def test_s3_start_stopped_local_container_then_wait(monkeypatch, tmp_path):
    local_profiles(tmp_path)
    probe_count = []
    def probe(_):
        probe_count.append(1)
        if len(probe_count) < 3:
            raise pf.ServiceUnavailable()
    started = []
    monkeypatch.setattr(pf, "_probe_service", probe)
    monkeypatch.setattr(pf, "_tcp_available", lambda *_: False)
    monkeypatch.setattr(pf, "_start_local_service", lambda service, create: started.append((service.container, create)))
    monkeypatch.setattr(pf.time, "sleep", lambda *_: None)
    assert "ready" in pf.run_preflight(s3_settings(), root=tmp_path)
    assert started == [("idm-minio", False)]


def test_pg_local_auto_start_can_be_disabled(monkeypatch, tmp_path):
    local_profiles(tmp_path)
    monkeypatch.setattr(pf, "_probe_service", lambda _: (_ for _ in ()).throw(pf.ServiceUnavailable()))
    monkeypatch.setattr(pf, "_start_local_service", lambda *_: pytest.fail("autostart disabled"))
    ticks = iter([0.0, 31.0])
    monkeypatch.setattr(pf.time, "monotonic", lambda: next(ticks))
    with pytest.raises(pf.PreflightError, match="No containers were touched"):
        pf.run_preflight(pg_settings(local_docker_autostart=False), root=tmp_path)


def test_unexpected_service_on_port_never_starts_container(monkeypatch, tmp_path):
    local_profiles(tmp_path)
    monkeypatch.setattr(pf, "_probe_service", lambda _: (_ for _ in ()).throw(pf.ServiceUnavailable()))
    monkeypatch.setattr(pf, "_tcp_available", lambda *_: True)
    monkeypatch.setattr(pf, "_start_local_service", lambda *_: pytest.fail("port owned by another process"))
    with pytest.raises(pf.PreflightError, match="Port 9000 is in use"):
        pf.run_preflight(s3_settings(), root=tmp_path)


def fake_inspect(service, *, image=None, volume=None, host_port=None, status="exited", password=None):
    if service.mode == "postgres":
        env = ["POSTGRES_USER=idm", "POSTGRES_PASSWORD=" + (password or "idm-local-password"), "POSTGRES_DB=idm"]
    else:
        env = ["MINIO_ROOT_USER=idm-local", "MINIO_ROOT_PASSWORD=" + (password or "local-minio-password-2026")]
    ports = {key: [{"HostIp": host, "HostPort": port if host_port is None else str(host_port)}]
             for key, (host, port) in pf._expected_ports(service).items()}
    return {"Name": "/" + service.container, "Config": {"Image": image or service.image, "Env": env},
            "Mounts": [{"Type": "volume", "Name": volume or service.volume,
                        "Destination": "/data" if service.mode == "s3" else "/var/lib/postgresql/data"}],
            "HostConfig": {"PortBindings": ports}, "State": {"Status": status}}


def test_unowned_container_rejected(monkeypatch, tmp_path):
    service = pf.find_local_service(s3_settings(), root_for_profiles(tmp_path))
    with pytest.raises(pf.PreflightError, match="different data volume"):
        pf._verify_container(service, fake_inspect(service, volume="other-data"))
    with pytest.raises(pf.PreflightError, match="different port bindings"):
        pf._verify_container(service, fake_inspect(service, host_port=8123))
    with pytest.raises(pf.PreflightError, match="different local credentials"):
        pf._verify_container(service, fake_inspect(service, password="wrong"))
    with pytest.raises(pf.PreflightError, match="configured image/name"):
        pf._verify_container(service, fake_inspect(service, image="other/image:latest"))


def root_for_profiles(tmp_path):
    local_profiles(tmp_path)
    return tmp_path


def test_stopped_owned_container_is_started(monkeypatch, tmp_path):
    root = root_for_profiles(tmp_path)
    service = pf.find_local_service(pg_settings(), root)
    actions = []
    monkeypatch.setattr(pf, "_ensure_docker_engine", lambda: None)
    def docker(*a, **k):
        actions.append(a)
        if a[0] == "inspect":
            return subprocess.CompletedProcess(a, 0, stdout=json.dumps([fake_inspect(service)]), stderr="")
        return subprocess.CompletedProcess(a, 0, stdout="ok", stderr="")
    monkeypatch.setattr(pf, "_docker", docker)
    pf._start_local_service(service, False)
    assert ("start", "idm-postgres") in actions


def test_missing_container_not_created_without_explicit_opt_in(monkeypatch, tmp_path):
    service = pf.find_local_service(s3_settings(), root_for_profiles(tmp_path))
    monkeypatch.setattr(pf, "_ensure_docker_engine", lambda: None)
    monkeypatch.setattr(pf, "_docker", lambda *a, **k: subprocess.CompletedProcess(a, 1, stderr="No such object"))
    with pytest.raises(pf.PreflightError, match="switch_s3.cmd"):
        pf._start_local_service(service, False)


def test_created_container_does_not_put_secret_in_commandline(monkeypatch, tmp_path):
    service = pf.find_local_service(s3_settings(), root_for_profiles(tmp_path))
    actions = []
    def docker(*a, **kw):
        actions.append((a, kw["env"]))
        return subprocess.CompletedProcess(a, 0, stdout="abc", stderr="")
    monkeypatch.setattr(pf, "_docker", docker)
    pf._create_container(service)
    argv, env = actions[0]
    assert service.password not in " ".join(argv)
    assert env["MINIO_ROOT_PASSWORD"] == service.password
    assert "io.image-dataset-manager.managed=true" in argv


def test_py_charm_launcher_reports_error_without_traceback(monkeypatch, capsys):
    import run as launcher
    from app.core import preflight
    monkeypatch.setattr(preflight, "run_preflight", lambda *a, **k: (_ for _ in ()).throw(pf.PreflightError("Docker Engine is not running.")))
    assert launcher.main(["--preflight-only"]) == 2
    err = capsys.readouterr().err
    assert "Docker Engine is not running" in err and "Traceback" not in err


def test_docker_engine_down_has_actionable_error_without_raw_daemon_output(monkeypatch):
    monkeypatch.setattr(pf.shutil, "which", lambda cmd: "docker" if cmd == "docker" else None)
    monkeypatch.setattr(pf, "_docker", lambda *a, **k: subprocess.CompletedProcess(a, 1, stdout="", stderr="private-error-details"))
    with pytest.raises(pf.PreflightError, match="Start Docker Desktop") as error:
        pf._ensure_docker_engine()
    assert "private-error-details" not in str(error.value)


def test_bad_s3_authorization_does_not_start_docker(monkeypatch, tmp_path):
    local_profiles(tmp_path)
    monkeypatch.setattr(pf, "_probe_service", lambda _: (_ for _ in ()).throw(pf.PreflightError("S3 endpoint responded with 403.")))
    monkeypatch.setattr(pf, "_start_local_service", lambda *_: pytest.fail("must not start Docker on 403"))
    with pytest.raises(pf.PreflightError, match="403"):
        pf.run_preflight(s3_settings(), root=tmp_path)

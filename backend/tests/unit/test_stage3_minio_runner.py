"""Test isolated real-MinIO Docker runner without touching Docker/network."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "run_stage3_minio_acceptance.py"
spec = importlib.util.spec_from_file_location("stage3_minio_runner", SCRIPT)
assert spec is not None and spec.loader is not None
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def cp(code=0, stdout=""):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr="")


def test_minio_runner_rejects_public_or_fixed_ports(monkeypatch):
    monkeypatch.setattr(runner, "_docker", lambda *args, **kwargs: cp(stdout="127.0.0.1:48621\n"))
    assert runner._port("docker", "test") == 48621
    for target in ["0.0.0.0:9000\n", "[::]:9000\n", "127.0.0.1:0\n"]:
        monkeypatch.setattr(runner, "_docker", lambda *args, **kwargs: cp(stdout=target))
        with pytest.raises(RuntimeError):
            runner._port("docker", "test")


def test_minio_runner_unavailable_docker_never_starts_container(monkeypatch):
    monkeypatch.setattr(runner.shutil, "which", lambda _: "docker")
    calls = []
    def fake_docker(docker, *args, **kwargs):
        calls.append(args)
        return cp(code=1)
    monkeypatch.setattr(runner, "_docker", fake_docker)
    assert runner.main() == 1
    assert calls == [("info", "--format", "{{.ServerVersion}}")]


def test_minio_runner_success_uses_ephemeral_server_and_cleans_it(monkeypatch, capsys):
    monkeypatch.setattr(runner.shutil, "which", lambda _: "docker")
    calls = []
    spawn = []
    cid = "f" * 64

    def fake_docker(docker, *args, **kwargs):
        calls.append(args)
        if args[0] == "run":
            assert "--rm" in args and "-d" in args
            assert "127.0.0.1::9000" in args
            assert any(x.startswith("MINIO_ROOT_PASSWORD=") for x in args)
            assert not any(x == "-v" or x == "--volume" for x in args)
            return cp(stdout=cid + "\n")
        if args[0] == "port":
            return cp(stdout="127.0.0.1:47131\n")
        return cp(stdout="true")

    def fake_pytest(args, **kwargs):
        spawn.append((args, kwargs))
        return cp()

    monkeypatch.setattr(runner, "_docker", fake_docker)
    monkeypatch.setattr(runner, "_await_ready", lambda *args: None)
    monkeypatch.setattr(runner.subprocess, "run", fake_pytest)
    assert runner.main() == 0
    assert calls[-1] == ("stop", "--time", "5", cid)
    assert len(spawn) == 1
    args, kwargs = spawn[0]
    assert args[-3:] == ["backend/tests/integration/test_real_minio_asset.py", "-v", "-s"]
    env = kwargs["env"]
    assert env["IDM_STAGE3_MINIO_ENDPOINT"] == "http://127.0.0.1:47131"
    assert env["IDM_STAGE3_MINIO_ACCEPTANCE"] == "1"
    assert env["IDM_STAGE3_MINIO_BUCKET"].startswith("idm-stage3-minio-")
    assert env["PYTHONNOUSERSITE"] == "1"
    output = capsys.readouterr().out
    assert "STAGE 3-D REAL MINIO ASSET ACCEPTANCE PASSED" in output
    assert env["IDM_STAGE3_MINIO_SECRET"] not in output


def test_minio_runner_failed_tests_still_clean_container(monkeypatch, capsys):
    monkeypatch.setattr(runner.shutil, "which", lambda _: "docker")
    calls = []
    def fake_docker(docker, *args, **kwargs):
        calls.append(args)
        if args[0] == "run":
            return cp(stdout="f" * 64)
        if args[0] == "port":
            return cp(stdout="127.0.0.1:49823")
        return cp(stdout="true")

    monkeypatch.setattr(runner, "_docker", fake_docker)
    monkeypatch.setattr(runner, "_await_ready", lambda *args: None)
    monkeypatch.setattr(runner.subprocess, "run", lambda *args, **kwargs: cp(code=1))
    assert runner.main() == 1
    assert calls[-1][0] == "stop"
    assert "ACCEPTANCE PASSED" not in capsys.readouterr().out


def test_upstream_requires_all_five_unique_cases(tmp_path):
    report = tmp_path / "upstream.xml"
    cases = [f'<testcase name="{name}"/>' for name in runner.UPSTREAM_CASES]
    assert len(cases) == 5
    for rows, expected in (
        (cases, True), (cases[:-1], False), (cases + cases[:1], False),
        ([cases[0].replace("/>", "><skipped/></testcase>"), *cases[1:]], False),
    ):
        report.write_text("<testsuite>" + "".join(rows) + "</testsuite>", encoding="utf-8")
        assert runner._upstream_report(report) is expected


def test_upstream_does_not_fall_back_to_silo(monkeypatch):
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **kw: cp(stdout="latest"))
    with pytest.raises(RuntimeError, match="upstream MinIO"):
        runner._upstream_image("docker")

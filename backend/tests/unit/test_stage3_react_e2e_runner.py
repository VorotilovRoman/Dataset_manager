"""Unit safety contracts for the isolated Stage 3-F React browser runner.

No backend, Vite, Chromium or network is launched by this file.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

RUNNER = Path(__file__).resolve().parents[3] / "scripts" / "run_stage3_react_e2e.py"
spec = importlib.util.spec_from_file_location("stage3_react_e2e_runner", RUNNER)
assert spec and spec.loader
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def test_isolated_sqlite_settings_override_existing_user_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "postgresql://live:secret@localhost:5432/work")
    monkeypatch.setenv("STORAGE_MODE", "s3")
    monkeypatch.setenv("LOCAL_DOCKER_AUTOSTART", "true")
    db = tmp_path / "asset-test.sqlite3"
    env = runner.isolated_env(db, "ephemeral-test-token", 43117)
    assert env["DATABASE_URL"] == f"sqlite:///{db.as_posix()}"
    assert env["STORAGE_MODE"] == "sql"
    assert env["LOCAL_DOCKER_AUTOSTART"] == "false"
    assert env["LOCAL_DOCKER_AUTOCREATE"] == "false"
    assert env["AUTO_MIGRATE"] == "true"
    assert env["PYTHONNOUSERSITE"] == "1"
    assert env["VITE_API_TARGET"] == "http://127.0.0.1:43117"
    assert env["API_TOKEN"] == "ephemeral-test-token"
    # The parent process, including the developer profile, is unchanged.
    assert __import__("os").environ["STORAGE_MODE"] == "s3"
    with pytest.raises(ValueError):
        runner.isolated_env(Path("relative.db"), "token", 43117)
    db.touch()
    with pytest.raises(ValueError):
        runner.isolated_env(db, "token", 43117)


def test_proxy_attestation_rejects_live_or_nonempty_storage(monkeypatch):
    replies = []
    def fake_read(url, token=None):
        replies.append((url, token))
        return 200, json.dumps({
            "mode": "sql", "provider": "sqlite",
            "records_count": 0, "blobs_count": 0,
        }).encode("utf-8")
    monkeypatch.setattr(runner, "_read", fake_read)
    runner._verify_proxy("http://127.0.0.1:43011", "ephemeral-test-token")
    assert replies == [(
        "http://127.0.0.1:43011/api/v1/storage/status", "ephemeral-test-token",
    )]
    for invalid in [
        {"mode": "s3"}, {"provider": "postgresql"},
        {"records_count": 1}, {"blobs_count": 2},
    ]:
        def unsafe_read(_url, token=None, invalid=invalid):
            data = {"mode": "sql", "provider": "sqlite",
                    "records_count": 0, "blobs_count": 0, **invalid}
            return 200, json.dumps(data).encode("utf-8")
        monkeypatch.setattr(runner, "_read", unsafe_read)
        with pytest.raises(RuntimeError, match="not connected to the empty disposable SQLite"):
            runner._verify_proxy("http://127.0.0.1:43011", "test")


def test_stop_only_managed_process():
    class FakeProcess:
        def __init__(self):
            self.alive = True
            self.terminate_calls = 0
            self.kill_calls = 0
        def poll(self):
            return None if self.alive else 0
        def terminate(self):
            self.terminate_calls += 1
            self.alive = False
        def wait(self, timeout):
            return 0
        def kill(self):
            self.kill_calls += 1
            self.alive = False
    managed = FakeProcess()
    other = FakeProcess()
    assert runner._stop(managed)
    assert managed.terminate_calls == 1
    assert managed.kill_calls == 0
    assert other.terminate_calls == 0
    assert runner._stop(managed)
    assert managed.terminate_calls == 1
    assert runner._stop(None)


def test_missing_node_fails_without_launching_or_touching_working_db(monkeypatch):
    monkeypatch.setattr(runner.shutil, "which", lambda _: None)
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Should never launch a child process")
    monkeypatch.setattr(runner.subprocess, "Popen", forbidden)
    monkeypatch.setattr(runner.subprocess, "run", forbidden)
    assert runner.main() == 1


def test_proxy_wait_retries_transient_http_timeout_without_disabling_attestation(monkeypatch):
    """Windows cold Vite->API proxy may exceed the first HTTP timeout."""
    class Running:
        returncode = None
        def poll(self):
            return None

    calls = []
    monkeypatch.setattr(runner.time, "sleep", lambda _: None)

    def initially_slow(url, token):
        calls.append((url, token))
        if len(calls) < 3:
            raise TimeoutError("cold proxy")
        return None

    monkeypatch.setattr(runner, "_verify_proxy", initially_slow)
    runner._wait_for_proxy(
        "http://127.0.0.1:40123", "unique-token",
        process=Running(), timeout_seconds=5,
    )
    assert calls == [("http://127.0.0.1:40123", "unique-token")] * 3


def test_proxy_wait_does_not_retry_wrong_storage_or_bad_auth(monkeypatch):
    """A working but unsafe backend or wrong token must fail immediately."""
    from urllib.error import HTTPError

    class Running:
        returncode = None
        def poll(self):
            return None

    calls = []
    monkeypatch.setattr(runner.time, "sleep", lambda _: None)

    def unsafe(url, token):
        calls.append(url)
        raise RuntimeError("Vite is not connected to the empty disposable SQLite backend")

    monkeypatch.setattr(runner, "_verify_proxy", unsafe)
    with pytest.raises(RuntimeError, match="not connected to the empty disposable SQLite"):
        runner._wait_for_proxy("http://127.0.0.1:40123", "token",
                               process=Running(), timeout_seconds=1)
    assert len(calls) == 1

    def unauthorized(url, token):
        raise HTTPError(url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(runner, "_verify_proxy", unauthorized)
    with pytest.raises(RuntimeError, match="HTTP 401"):
        runner._wait_for_proxy("http://127.0.0.1:40123", "token",
                               process=Running(), timeout_seconds=1)


def test_proxy_wait_aborts_if_its_own_vite_process_has_exited(monkeypatch):
    class Exited:
        returncode = 1
        def poll(self):
            return 1

    monkeypatch.setattr(runner, "_verify_proxy", lambda *_: (
        _ for _ in ()).throw(AssertionError("must not reach proxy")))
    with pytest.raises(RuntimeError, match="Isolated Vite API proxy exited"):
        runner._wait_for_proxy("http://127.0.0.1:40123", "token",
                               process=Exited(), timeout_seconds=1)


def test_cleanup_retries_windows_sqlite_sharing_violation(monkeypatch):
    import shutil
    import tempfile

    with tempfile.TemporaryDirectory(
        prefix="idm-stage3-react-e2e-", ignore_cleanup_errors=True,
    ) as dirname:
        folder = Path(dirname)
        (folder / "assets-test.sqlite3").write_bytes(b"temporary database")
        real_remove = shutil.rmtree
        sleeps = []
        attempts = []

        def initially_locked(path, *args, **kwargs):
            attempts.append(path)
            if len(attempts) < 3:
                raise PermissionError(13, "Windows file temporarily locked")
            return real_remove(path, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(runner.shutil, "rmtree", initially_locked)
            patch.setattr(runner.time, "sleep", lambda seconds: sleeps.append(seconds))
            assert runner._cleanup_isolated_directory(
                folder, attempts=4, delay_seconds=0.01,
            )

        assert len(attempts) == 3
        assert sleeps == [0.01, 0.01]
        assert not folder.exists()


def test_cleanup_reports_persistent_windows_file_lock_without_false_pass(monkeypatch):
    import tempfile

    with tempfile.TemporaryDirectory(
        prefix="idm-stage3-react-e2e-", ignore_cleanup_errors=True,
    ) as dirname:
        folder = Path(dirname)
        (folder / "assets-test.sqlite3").write_bytes(b"temporary database")
        attempts = []

        def always_locked(path, *args, **kwargs):
            attempts.append(path)
            raise PermissionError(13, "Windows file locked by another process")

        with monkeypatch.context() as patch:
            patch.setattr(runner.shutil, "rmtree", always_locked)
            patch.setattr(runner.time, "sleep", lambda seconds: None)
            assert not runner._cleanup_isolated_directory(
                folder, attempts=3, delay_seconds=0,
            )
        assert folder.exists()
        assert len(attempts) == 3
        # The outer tempfile context still owns this test directory and
        # cleans it up after the simulated lock is removed.


def test_cleanup_refuses_unrelated_directory_without_deleting_it(monkeypatch, tmp_path):
    folder = tmp_path / "developer-project-data"
    folder.mkdir()
    (folder / "assets-test.sqlite3").write_bytes(b"do-not-remove")

    def forbidden_remove(*args, **kwargs):
        raise AssertionError("must never touch unrelated developer files")

    monkeypatch.setattr(runner.shutil, "rmtree", forbidden_remove)
    with pytest.raises(ValueError, match="Refusing cleanup outside"):
        runner._cleanup_isolated_directory(folder, attempts=2)
    assert (folder / "assets-test.sqlite3").read_bytes() == b"do-not-remove"


def test_exited_server_records_windows_code_without_probing_reused_port(monkeypatch, capsys):
    from unittest.mock import Mock
    child = Mock(pid=321)
    child.poll.return_value = -1073741819
    monkeypatch.setattr(runner.socket, "create_connection", lambda *a, **k: pytest.fail("port reused"))
    runner._server_snapshot("backend", child, 34567)
    assert "pid=321 port=34567 exit=-1073741819 (0xC0000005) tcp=not-probed" in capsys.readouterr().err
    child.terminate.assert_not_called()


def test_server_exits_during_probe(monkeypatch, capsys):
    from unittest.mock import Mock
    child = Mock(pid=123)
    child.poll.side_effect = [None, 7]
    connect = Mock(side_effect=ConnectionRefusedError(111, "private message"))
    monkeypatch.setattr(runner.socket, "create_connection", connect)
    runner._server_snapshot("Vite", child, 34567)
    connect.assert_called_once_with(("127.0.0.1", 34567), timeout=1)
    report = capsys.readouterr().err
    assert "exit=7" in report and "ConnectionRefusedError" in report
    assert "private message" not in report


def test_live_server_probe_closes_connection_without_sending_data(monkeypatch, capsys):
    from unittest.mock import MagicMock
    child = MagicMock(pid=234)
    child.poll.return_value = None
    connect = MagicMock()
    monkeypatch.setattr(runner.socket, "create_connection", connect)
    runner._server_snapshot("backend", child, 34567)
    assert "running tcp=connected" in capsys.readouterr().err
    connect.return_value.__exit__.assert_called_once()
    connect.return_value.__enter__.return_value.sendall.assert_not_called()

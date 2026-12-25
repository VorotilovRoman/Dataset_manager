"""Installed lifecycle tests: real socket/OS lock and cooperative ASGI shutdown."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import installed_manager as manager
from idm_lifecycle import (
    Busy, LifecycleError, backend_busy, bind_listener, exclusive, read_record,
    request_stop, runtime_dir, stop_path, write_record,
)

APP = Path(__file__).resolve().parents[1]
NONCE = "a" * 32
OTHER = "b" * 32
CHILD = r"""
import sys
from pathlib import Path
from fastapi import FastAPI
from managed_server import serve_managed

app = FastAPI()

@app.get("/api/v1/health/ready")
def health():
    return {"status": "ready"}

raise SystemExit(serve_managed(lambda: app, Path(sys.argv[1]), Path(sys.argv[2]),
                               sys.argv[3], port=int(sys.argv[4])))
"""


class LifecycleTests(unittest.TestCase):
    def test_desktop_early_failure_reported_after_browser_launch(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(manager, "spawn") as spawn, \
                patch.object(manager.webbrowser, "open", return_value=True) as browser:
            root = Path(folder)
            spawn.return_value.wait.return_value = 1
            with self.assertRaisesRegex(LifecycleError, "Desktop exited with code 1"):
                manager.launch_clients("both", root, root, "a" * 32)
            browser.assert_called_once()
            self.assertNotIn(spawn.call_args.kwargs["ticket"], browser.call_args.args[0])

    def test_browser_failure_does_not_skip_desktop(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(manager, "spawn") as spawn, \
                patch.object(manager.webbrowser, "open", return_value=False):
            root = Path(folder)
            spawn.return_value.wait.side_effect = subprocess.TimeoutExpired("desktop", 3)
            with self.assertRaisesRegex(LifecycleError, "Browser did not open"):
                manager.launch_clients("both", root, root, "b" * 32)
            spawn.assert_called_once()
            spawn.return_value.kill.assert_not_called()

    def test_installed_children_ignore_libpq_overrides(self):
        overrides = {"PGHOSTADDR": "192.0.2.10", "pgservice": "other", "PGOPTIONS": "other",
                     "PATH": "fixture-path", "KEEP": "fixture", "AWS_CA_BUNDLE": "other.pem",
                     "aws_profile": "other", "https_proxy": "http://proxy.invalid"}
        with patch.dict(os.environ, overrides, clear=True):
            env = manager.child_env(Path("fixture-state"))
            self.assertFalse(any(key.upper().startswith("PG") for key in env))
            self.assertEqual(env["PATH"], "fixture-path")
            self.assertEqual(env["KEEP"], "fixture")
            self.assertEqual(env["IDM_STATE_ROOT"], "fixture-state")
            self.assertEqual(env["AWS_CONFIG_FILE"], os.devnull)
            self.assertEqual(env["NO_PROXY"], "127.0.0.1,localhost")
            for key in ("AWS_CA_BUNDLE", "AWS_PROFILE", "HTTPS_PROXY"):
                self.assertNotIn(key, {k.upper() for k in env})
            self.assertEqual(os.environ["PGHOSTADDR"], "192.0.2.10")

    def test_exclusive_lock_and_stale_record(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder).resolve()
            runtime = runtime_dir(state)
            with exclusive(runtime / "installed-backend.lock"):
                write_record(runtime, NONCE, APP)
                self.assertTrue(backend_busy(runtime))
                with self.assertRaises(Busy):
                    with exclusive(runtime / "installed-backend.lock"):
                        self.fail("second owner acquired lock")
            self.assertFalse(backend_busy(runtime))
            self.assertEqual(read_record(runtime)["instance"], NONCE)
            manager.stop_backend(APP, runtime)
            self.assertFalse(stop_path(runtime, NONCE).exists())

    def test_foreign_port_is_never_adopted(self):
        with tempfile.TemporaryDirectory() as folder, bind_listener(0) as listener:
            state = Path(folder).resolve()
            runtime = runtime_dir(state)
            port = listener.getsockname()[1]
            with patch.object(manager, "bind_listener", side_effect=lambda: bind_listener(port)), \
                    patch.object(manager, "spawn") as spawn:
                with self.assertRaisesRegex(LifecycleError, "occupied"):
                    manager.ensure_backend(APP, state, runtime)
                spawn.assert_not_called()
            self.assertEqual(listener.getsockname()[1], port)

    def test_server_command_follows_fallback_without_opening_clients(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            app = root / "versions" / "candidate"
            (root / "installation.json").write_text("{}")
            with patch.object(manager, "APP", app), patch.object(manager, "installation_state", return_value=root), \
                    patch.object(manager, "bind_listener", side_effect=[OSError("occupied"), bind_listener(0)]), \
                    patch.object(manager, "wait_ready"), patch.object(manager, "spawn") as spawn, \
                    patch.object(manager, "owned_record", side_effect=lambda *_: {
                        "instance": spawn.call_args.args[0][-4], "port": 8001}), \
                    patch.object(manager, "ready", return_value=True) as ready, \
                    patch.object(manager.webbrowser, "open") as browser:
                self.assertEqual(manager.main(["server"]), 0)
                args = spawn.call_args.args[0]
                self.assertEqual(args[args.index("--managed-port") + 1], "8001")
                ready.assert_called_once_with(args[args.index("--managed-instance") + 1], 8001)
                browser.assert_not_called()
                spawn.assert_called_once()

    def test_fallback_clients_share_selected_port(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(manager, "spawn") as spawn, \
                patch.object(manager, "wait_ready"), patch.object(manager, "bind_listener") as bind, \
                patch.object(manager.webbrowser, "open", return_value=True) as browser:
            state = Path(folder).resolve()
            runtime = runtime_dir(state)
            bind.side_effect = [OSError("occupied"), bind_listener(0)]
            nonce = manager.ensure_backend(APP, state, runtime, fallback=True)
            args = spawn.call_args.args[0]
            self.assertEqual(args[args.index("--managed-port") + 1], "8001")
            spawn.return_value.wait.side_effect = subprocess.TimeoutExpired("desktop", 3)
            manager.launch_clients("both", state, runtime, nonce, 8001)
            self.assertTrue(browser.call_args.args[0].startswith("http://127.0.0.1:8001/#idm-launch="))
            self.assertEqual(spawn.call_args.kwargs["port"], 8001)
            with self.assertRaises(LifecycleError):
                manager.launch_clients("web", state, runtime, nonce, 8011)

    def test_active_other_version_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder).resolve()
            runtime = runtime_dir(state)
            with exclusive(runtime / "installed-backend.lock"):
                write_record(runtime, NONCE, APP / "different")
                with self.assertRaisesRegex(LifecycleError, "ownership"):
                    manager.stop_backend(APP, runtime)
                self.assertFalse(stop_path(runtime, NONCE).exists())

    def test_no_lock_probe_before_child_record(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = runtime_dir(Path(folder).resolve())
            with patch.object(manager, "START_TIMEOUT", 0.01), \
                    patch.object(manager, "backend_busy") as busy:
                with self.assertRaisesRegex(LifecycleError, "timed out"):
                    manager.wait_ready(runtime, APP, NONCE)
                busy.assert_not_called()

    def test_stop_pending_is_not_reported_ready(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = runtime_dir(Path(folder).resolve())
            with exclusive(runtime / "installed-backend.lock"):
                write_record(runtime, NONCE, APP)
                request_stop(runtime, NONCE)
                with patch.object(manager, "ready", return_value=True) as ready:
                    with self.assertRaisesRegex(LifecycleError, "shutdown"):
                        manager.wait_ready(runtime, APP, NONCE)
                    self.assertEqual(manager.status(APP, runtime), 2)
                    ready.assert_not_called()

    def test_installation_identity_mismatch(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            app = root / "versions" / "v1.0.0"
            app.mkdir(parents=True)
            state = root / "state"
            state.mkdir()
            (state / ".env").touch()
            (app / "manifest.json").write_text(json.dumps({"version": "v1.0.0", "commit": NONCE}))
            receipt = {"format": 1, "state": "state", "version": "v1.0.0", "commit": NONCE}
            (root / "installation.json").write_text(json.dumps(receipt))
            self.assertEqual(manager.installation_state(app), state)
            receipt["commit"] = OTHER
            (root / "installation.json").write_text(json.dumps(receipt))
            with self.assertRaisesRegex(LifecycleError, "identity"):
                manager.installation_state(app)

    def test_real_server_cooperative_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder).resolve()
            runtime = runtime_dir(state)
            env = os.environ.copy()
            env["PYTHONPATH"] = str(APP / "backend")
            with bind_listener(0) as listener:
                port = listener.getsockname()[1]
            for nonce in (NONCE, OTHER):
                with self.subTest(nonce=nonce):
                    proc = subprocess.Popen(
                        [sys.executable, "-c", CHILD, str(state), str(APP), nonce, str(port)],
                        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    )
                    try:
                        deadline = time.monotonic() + 15
                        while time.monotonic() < deadline and proc.poll() is None:
                            if manager.ready(nonce, port):
                                break
                            time.sleep(0.1)
                        else:
                            self.fail("Fixture server did not become ready")
                        self.assertTrue(backend_busy(runtime))
                        self.assertEqual(read_record(runtime)["instance"], nonce)
                        wrong = "c" * 32
                        self.assertFalse(manager.ready(wrong, port))
                        request_stop(runtime, wrong)
                        time.sleep(0.3)
                        self.assertIsNone(proc.poll())
                        with patch.object(manager, "STOP_TIMEOUT", 15):
                            manager.stop_backend(APP, runtime)
                        output, _ = proc.communicate(timeout=15)
                        self.assertEqual(proc.returncode, 0, output.decode(errors="replace"))
                        self.assertFalse(backend_busy(runtime))
                        self.assertIsNone(read_record(runtime))
                        self.assertFalse(stop_path(runtime, nonce).exists())
                        stop_path(runtime, wrong).unlink()
                    finally:
                        # Test fixture only: a hung test child must not leak.
                        if proc.poll() is None:
                            proc.kill()
                        proc.communicate(timeout=10)


if __name__ == "__main__":
    unittest.main()

"""Actual filesystem and OS lock tests for safe installed deactivation."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from installed_dispatch import active_app

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from idm_lifecycle import Busy, LifecycleError, bind_listener, exclusive, runtime_dir  # noqa: E402
import installed_uninstall as uninstall  # noqa: E402


class UninstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.app = self.root / "versions" / "v1.2.3"
        self.app.mkdir(parents=True)
        self.state = self.root / "state"
        self.runtime = runtime_dir(self.state)
        self.receipt = self.root / "installation.json"
        self.doc = {"format": 1, "version": self.app.name, "commit": "a" * 40,
                    "state": "state", "storage": "sqlite", "launcher_version": self.app.name}
        self.receipt.write_text(json.dumps(self.doc))
        (self.app / "manifest.json").write_text(json.dumps(self.doc))
        self.marker = self.state / "uninstalled.json"
        self.files = {self.state / ".env": b"secret fixture", self.state / "data" / "idm.sqlite3": b"data fixture",
                      self.state / "backup.zip": b"backup fixture", self.root / "user.txt": b"unknown fixture"}
        for path, data in self.files.items():
            path.write_bytes(data)

    def assert_preserved(self):
        for path, data in self.files.items():
            self.assertEqual(path.read_bytes(), data)

    def deactivate(self):
        with patch.object(uninstall, "bind_listener", side_effect=lambda: bind_listener(0)):
            uninstall.deactivate(self.app, self.state, self.runtime)

    def test_deactivation_retains_state_and_disables_dispatch(self):
        self.assertEqual(active_app(self.root), self.app)
        self.deactivate()
        self.assertFalse(self.receipt.exists())
        self.assertEqual(json.loads(self.marker.read_text()), self.doc)
        with self.assertRaises(FileNotFoundError):
            active_app(self.root)
        self.assert_preserved()

    def test_separate_state_retains_owner_and_uses_same_volume_marker(self):
        from installed_state import OWNER, owner_document

        external = self.root.parent / ("external-" + self.root.name)
        external.mkdir()
        import shutil
        self.addCleanup(shutil.rmtree, external)
        (external / ".env").write_text("fixture")
        runtime = runtime_dir(external)
        owner = owner_document(self.root, "b" * 32)
        (external / OWNER).write_text(json.dumps(owner))
        doc = dict(self.doc, format=2, state=str(external), state_id="b" * 32)
        self.receipt.write_text(json.dumps(doc))
        (external / "data" / "idm.sqlite3").write_bytes(b"external fixture")
        self.assertEqual(active_app(self.root), self.app)
        with patch.object(uninstall, "bind_listener", side_effect=lambda: bind_listener(0)):
            uninstall.deactivate(self.app, external, runtime)
        self.assertFalse(self.receipt.exists())
        self.assertEqual(json.loads((self.root / "uninstalled.json").read_text()), doc)
        self.assertFalse((external / "uninstalled.json").exists())
        self.assertEqual(json.loads((external / OWNER).read_text()), owner)
        self.assertEqual((external / "data" / "idm.sqlite3").read_bytes(), b"external fixture")
        self.assert_preserved()

    def test_busy_backend_or_maintenance_refuses(self):
        for name in ("installed-backend.lock", "storage-maintenance.lock"):
            with exclusive(self.runtime / name):
                with self.assertRaises(Busy):
                    self.deactivate()
            self.assertTrue(self.receipt.exists())
            self.assertFalse(self.marker.exists())
            self.assert_preserved()

    def test_foreign_port_refuses(self):
        with bind_listener(0) as listener:
            port = listener.getsockname()[1]
            with patch.object(uninstall, "bind_listener", side_effect=lambda: bind_listener(port)):
                with self.assertRaises(OSError):
                    uninstall.deactivate(self.app, self.state, self.runtime)
            self.assertEqual(listener.getsockname()[1], port)
        self.assertEqual(active_app(self.root), self.app)
        self.assert_preserved()

    def test_foreign_identity_refuses(self):
        (self.app / "manifest.json").write_text(json.dumps(dict(self.doc, commit="b" * 40)))
        with self.assertRaisesRegex(LifecycleError, "identity"):
            self.deactivate()
        self.assertTrue(self.receipt.exists())
        self.assertFalse(self.marker.exists())
        self.assert_preserved()

    def test_verify_reinstall_requires_new_registration_matching_build_and_files(self):
        import reinstall_windows as wizard
        from installed_maintenance import SCHEMA

        (self.app / "manifest.json").write_text(json.dumps(dict(self.doc, schema=SCHEMA)))
        for path in (self.app / "scripts/installed_dispatch.py", self.app / ".venv/Scripts/python.exe",
                     self.root / "start.cmd", self.root / "uninstall.cmd"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        with patch.object(wizard, "registered_roots", return_value={self.root}):
            wizard.verify_install(self.doc["commit"])
            with self.assertRaisesRegex(ValueError, "unconfirmed"):
                wizard.verify_install(self.doc["commit"], {self.root})
            with self.assertRaisesRegex(ValueError, "differs"):
                wizard.verify_install("b" * 40)
            (self.root / "start.cmd").unlink()
            with self.assertRaisesRegex(ValueError, "Missing"):
                wizard.verify_install(self.doc["commit"])
        self.assert_preserved()

    def test_panel_cleanup_checks_registration_and_preserves_data(self):
        import reinstall_windows as wizard
        import errno
        import installed_maintenance as maintenance
        import shutil

        expected = wizard.expected_launchers(self.doc)
        self.assertIn("start_desktop.cmd", expected)
        (self.root / "stop.cmd").write_bytes(b"modified")
        script = self.root / "uninstall_windows.ps1"
        shutil.copyfile(Path(wizard.__file__).with_name(script.name), script)
        with self.assertRaises(ValueError):
            wizard.clean_launchers(self.root, expected)
        with patch.object(maintenance, "bind_listener", side_effect=[
                PermissionError(errno.EACCES, "httpd"), bind_listener(0)]):
            uninstall.deactivate(self.app, self.state, self.runtime, fallback=True)
        with patch.object(wizard, "registered", return_value=False):
            self.assertFalse(wizard.removed(self.root, self.state, self.doc))
        shutil.rmtree(self.root / "versions")
        with patch.object(wizard, "registered", return_value=True):
            self.assertFalse(wizard.removed(self.root, self.state, self.doc))
        with patch.object(wizard, "registered", return_value=False):
            self.assertTrue(wizard.removed(self.root, self.state, self.doc))
            with self.assertRaises(ValueError):
                wizard.removed(self.root, self.state, dict(self.doc, commit="c" * 40))
        wizard.clean_launchers(self.root, expected)
        self.assertFalse(script.exists())
        self.assertEqual((self.root / "stop.cmd").read_bytes(), b"modified")
        self.assert_preserved()

    def test_panel_busy_does_not_deactivate(self):
        for lock in ("installed-backend.lock", "storage-maintenance.lock"):
            with exclusive(self.runtime / lock), self.assertRaises(Busy):
                uninstall.deactivate(self.app, self.state, self.runtime, fallback=True)
        self.assertEqual(active_app(self.root), self.app)
        self.assert_preserved()

    def test_existing_marker_refuses(self):
        self.marker.write_bytes(b"previous")
        with self.assertRaisesRegex(LifecycleError, "deactivation"):
            self.deactivate()
        self.assertEqual(self.marker.read_bytes(), b"previous")
        self.assertTrue(self.receipt.exists())
        self.assert_preserved()

    def test_atomic_move_failure_keeps_active(self):
        with patch.object(uninstall.os, "replace", side_effect=OSError("fixture")):
            with self.assertRaises(OSError):
                self.deactivate()
        self.assertEqual(active_app(self.root), self.app)
        self.assertFalse(self.marker.exists())
        self.assert_preserved()


if __name__ == "__main__":
    unittest.main()

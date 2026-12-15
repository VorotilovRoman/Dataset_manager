"""Portable state ownership and compatibility checks."""
import json
from pathlib import Path
import tempfile
import unittest

from installed_state import OWNER, deactivation_marker, owner_document, planned_state, resolve_state


class InstalledStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "code"
        self.state = self.base / "data"
        self.identity = "a" * 32
        self.receipt = {"format": 2, "state": str(self.state), "state_id": self.identity}

    def create_external(self):
        self.state.mkdir()
        (self.state / ".env").write_text("fixture")
        (self.state / OWNER).write_text(json.dumps(owner_document(self.root, self.identity)))

    def test_legacy_and_new_path_planning(self):
        self.assertEqual(planned_state(self.root, None), self.root / "state")
        self.assertEqual(planned_state(self.root, self.state), self.state)
        self.assertFalse(self.state.exists())
        for path in (self.root, self.root / "versions" / "data", self.base, self.base / ("x" * 120)):
            with self.subTest(path=path), self.assertRaises(ValueError):
                planned_state(self.root, path)

    def test_existing_data_refused(self):
        self.create_external()
        with self.assertRaisesRegex(ValueError, "existing data"):
            planned_state(self.root, self.state)
        self.assertEqual((self.state / ".env").read_text(), "fixture")

    def test_owner_binding_and_marker(self):
        self.create_external()
        self.assertEqual(resolve_state(self.root, self.receipt), self.state)
        self.assertEqual(deactivation_marker(self.root, self.state, self.receipt), self.root / "uninstalled.json")
        for bad in (dict(self.receipt, state_id="b" * 32), dict(self.receipt, state="relative"),
                    dict(self.receipt, state=str(self.root / "versions")), dict(self.receipt, format=3)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                resolve_state(self.root, bad)
        with self.assertRaisesRegex(ValueError, "another installation"):
            resolve_state(self.base / "other-code", self.receipt)

    def test_missing_marker_and_env_refused(self):
        self.create_external()
        (self.state / OWNER).unlink()
        with self.assertRaisesRegex(ValueError, "ownership marker"):
            resolve_state(self.root, self.receipt)
        (self.state / OWNER).write_text(json.dumps(owner_document(self.root, self.identity)))
        (self.state / ".env").unlink()
        with self.assertRaisesRegex(ValueError, "installation state"):
            resolve_state(self.root, self.receipt)

    def test_missing_parent_and_redirected_path_refused(self):
        with self.assertRaisesRegex(ValueError, "Parent"):
            planned_state(self.root, self.base / "missing" / "data")
        self.create_external()
        redirect = self.base / "redirect"
        try:
            redirect.symlink_to(self.state, target_is_directory=True)
        except OSError:
            # Windows non-developer accounts may not create symlinks.
            self.assertFalse(redirect.exists())
        else:
            with self.assertRaisesRegex(ValueError, "ordinary absolute path"):
                resolve_state(self.root, dict(self.receipt, state=str(redirect)))

    def test_legacy_receipt_compatible(self):
        state = self.root / "state"
        state.mkdir(parents=True)
        (state / ".env").touch()
        receipt = {"format": 1, "state": "state"}
        self.assertEqual(resolve_state(self.root, receipt), state)
        self.assertEqual(deactivation_marker(self.root, state, receipt), state / "uninstalled.json")


if __name__ == "__main__":
    unittest.main()

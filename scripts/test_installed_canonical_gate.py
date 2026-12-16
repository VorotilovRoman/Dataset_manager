"""Offline command and path safety tests."""
import argparse
from pathlib import Path
import tempfile
import unittest

import installed_canonical as canonical


def args(action, **kwargs):
    return argparse.Namespace(**({"action": action, "backup": None, "output": None,
                                  "target_profile": None, "target_sqlite": None,
                                  "offline_confirmed": False, "dry_run": False, "resume": False} | kwargs))


class InstalledCanonicalTests(unittest.TestCase):
    def test_requires_offline_confirmation(self):
        for action in ("storage-check", "storage-export", "storage-restore"):
            with self.assertRaisesRegex(ValueError, "offline-confirmed"):
                canonical.command_args(args(action))

    def test_rejects_mixed_target_and_invalid_actions(self):
        for extra in ({}, {"target_profile": Path("profile"), "target_sqlite": Path("db")}):
            with self.assertRaises(ValueError):
                canonical.command_args(args("storage-restore", backup=Path("package"),
                                            offline_confirmed=True, **extra))
        with self.assertRaises(ValueError):
            canonical.command_args(args("storage-check", offline_confirmed=True, resume=True))

    def test_verify_and_export_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            self.assertEqual(canonical.command_args(args("storage-verify", backup=root)),
                             ["storage-verify", "--backup", str(root)])
            output = root / "export"
            self.assertEqual(canonical.command_args(args("storage-export", output=output,
                                                         offline_confirmed=True)),
                             ["storage-export", "--output", str(output), "--offline-confirmed"])

    def test_separate_new_output(self):
        with tempfile.TemporaryDirectory() as folder:
            parent = Path(folder).resolve()
            root, state = parent / "app", parent / "state"
            root.mkdir()
            state.mkdir()
            for path in (root, state, root / "backup", state / "backup", parent):
                with self.assertRaises(ValueError):
                    canonical.separate_output(path, root, state)
            self.assertEqual(canonical.separate_output(parent / "backup", root, state), parent / "backup")


if __name__ == "__main__":
    unittest.main()

"""Portable shortcut command tests; Windows COM creation needs a real Windows gate."""
import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import installed_shortcuts as shortcuts


class ShortcutTests(unittest.TestCase):
    def test_missing_launcher_refused_before_shell(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            with patch.object(shortcuts.os, "name", "nt"), patch.object(shortcuts.subprocess, "run") as run:
                # Path is constructed before patching os.name; Windows is not actually invoked.
                with self.assertRaisesRegex(RuntimeError, "launcher"):
                    shortcuts.create_shortcuts(root)
                run.assert_not_called()

    def test_web_only_shortcuts_do_not_require_desktop_launcher(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name in ("start_web.cmd", "stop.cmd"):
                (root / name).touch()
            with patch.object(shortcuts.os, "name", "nt"), patch.object(shortcuts.subprocess, "run") as run:
                shortcuts.create_shortcuts(root, "web")
                self.assertEqual(run.call_args.kwargs["env"]["IDM_SHORTCUT_CLIENTS"], "web")
                with self.assertRaisesRegex(RuntimeError, "launcher"):
                    shortcuts.create_shortcuts(root, "both")

    def test_paths_passed_as_data_not_script(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "data with spaces & symbols"
            root.mkdir()
            for name in ("start_web.cmd", "start_desktop.cmd", "start_both.cmd", "stop.cmd"):
                (root / name).touch()
            with patch.object(shortcuts.os, "name", "nt"), patch.object(shortcuts.subprocess, "run") as run:
                shortcuts.create_shortcuts(root)
                args = run.call_args.args[0]
                self.assertEqual(args[0], "powershell.exe")
                script = base64.b64decode(args[-1]).decode("utf-16-le")
                self.assertNotIn(str(root), script)
                self.assertEqual(run.call_args.kwargs["env"]["IDM_SHORTCUT_ROOT"], str(root))
                self.assertIn("Shortcut name already used", script)
                self.assertTrue(run.call_args.kwargs["check"])


if __name__ == "__main__":
    unittest.main()

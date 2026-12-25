"""Portable shortcut command tests; Windows COM creation needs a real Windows gate."""
import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import installed_shortcuts as shortcuts


class ShortcutTests(unittest.TestCase):
    def test_icon_and_desktop_links(self):
        icon = shortcuts.ICON.read_bytes()
        self.assertEqual(icon[:4], b"\x00\x00\x01\x00")
        sizes = {icon[6 + 16 * i] or 256 for i in range(int.from_bytes(icon[4:6], "little"))}
        self.assertTrue({16, 32, 48, 256} <= sizes)
        self.assertIn("$shortcut.IconLocation", shortcuts.SCRIPT)
        cleanup = Path(shortcuts.__file__).with_name("uninstall_windows.ps1").read_text()
        for name, target in (("Web", "start_web.cmd"), ("Desktop", "start_desktop.cmd")):
            entry = f"Folder=$desktop; Name='Image Dataset Manager - {name}.lnk'; Target='{target}'"
            self.assertIn(entry, shortcuts.SCRIPT)
            self.assertIn(entry, cleanup)

    def test_startup_errors_ignore_old_logs_and_hide_contents(self):
        from open_installed import startup_errors
        with tempfile.TemporaryDirectory() as folder:
            logs = Path(folder).resolve()
            old = logs / ("backend-" + "a" * 32 + ".log")
            new = logs / ("desktop-" + "b" * 32 + ".log")
            for path in (old, new):
                path.write_text("Traceback (most recent call last):\nRuntimeError: private text")
            self.assertEqual(startup_errors(logs, {old}), [new.name + ": RuntimeError"])

    def test_port_diagnostics_only_read_process_metadata(self):
        import open_installed as launcher
        from contextlib import redirect_stdout
        from io import StringIO
        with patch.dict(launcher.os.environ, SystemRoot="Windows"), \
                patch.object(launcher, "bind_listener", side_effect=OSError(10048, "busy")), \
                patch.object(launcher.subprocess, "run") as run, redirect_stdout(StringIO()) as output:
            run.return_value.stdout = b"[Port] PID=123 Process=test"
            launcher.diagnose_port()
            self.assertIn("PID=123", output.getvalue())
            query = run.call_args.args[0][-1]
            self.assertIn("Get-NetTCPConnection", query)
            self.assertNotIn("Stop-Process", query)
            self.assertNotIn("CommandLine", query)

    def test_reserved_port_without_listener(self):
        import open_installed as launcher
        from contextlib import redirect_stdout
        from io import StringIO
        from types import SimpleNamespace
        with patch.dict(launcher.os.environ, SystemRoot="Windows"), \
                patch.object(launcher, "bind_listener", side_effect=OSError(10013, "denied")), \
                patch.object(launcher.subprocess, "run") as run, redirect_stdout(StringIO()) as output:
            run.side_effect = [SimpleNamespace(stdout=b""),
                               SimpleNamespace(stdout=b"  7000 7099\r\n 7999 8098  *\r\n")]
            launcher.diagnose_port()
            self.assertIn("IPv4 range 7999-8098", output.getvalue())
            self.assertIn("show", run.call_args.args[0])

    def test_existing_install_launch(self):
        import open_installed as launcher
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            app = root / "versions/v1.0.0"
            app.mkdir(parents=True)
            (root / "state").mkdir()
            (root / "state/.env").touch()
            (app / "manifest.json").write_text('{"version":"v1.0.0","commit":"test"}')
            receipt = root / "installation.json"
            for clients, expected in (("web", "start_web.cmd"), ("both", "start_both.cmd")):
                receipt.write_text('{"format":1,"state":"state","version":"v1.0.0","commit":"test",'
                                   '"client_mode":"' + clients + '"}')
                (root / expected).touch()
                with patch.dict(launcher.os.environ, SystemRoot="Windows"), \
                        patch.object(launcher.subprocess, "run") as run, patch.object(launcher, "create_shortcuts") as links:
                    run.return_value.returncode = 2
                    self.assertEqual(launcher.launch(root, "auto", True), 2)
                    self.assertEqual(run.call_args.args[0][-1], expected)
                    self.assertEqual(run.call_args.kwargs["cwd"], root)
                    links.assert_called_once_with(root, clients)
                    if clients == "web":
                        with self.assertRaisesRegex(ValueError, "not installed"):
                            launcher.launch(root, "desktop", False)
                    run.assert_called_once()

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

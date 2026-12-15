"""Portable client-mode contract tests."""
from pathlib import Path
import unittest

from installed_components import client_mode, receipt_client_mode, requirement_args, require_action


class InstalledComponentsTests(unittest.TestCase):
    def test_legacy_defaults_to_both(self):
        self.assertEqual(receipt_client_mode({"format": 1}), "both")
        self.assertEqual(receipt_client_mode({"format": 2}), "both")
        self.assertEqual(receipt_client_mode({"client_mode": "web"}), "web")

    def test_requirements_only_include_selected_client(self):
        app = Path("fixture")
        self.assertEqual(requirement_args(app, "web"), ["-r", str(app / "backend" / "requirements.txt")])
        self.assertEqual(requirement_args(app, "both"), ["-r", str(app / "backend" / "requirements.txt"),
                                                         "-r", str(app / "frontend_2" / "requirements.txt")])

    def test_desktop_actions_refused_in_web_mode(self):
        for action in ("desktop", "both"):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "not installed"):
                require_action("web", action)
            require_action("both", action)
        for action in ("web", "server", "stop", "status", "backup", "update", "shortcuts", "deactivate"):
            require_action("web", action)

    def test_invalid_modes_fail_closed(self):
        for mode in ("desktop", "", None, 0, True, "WEB"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                client_mode(mode)

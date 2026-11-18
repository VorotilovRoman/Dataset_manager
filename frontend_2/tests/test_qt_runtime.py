"""Portable Qt font lookup: never hardcode a PC's absolute user path."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from frontend_2.app.qt_runtime import configure_font_directory


class FontDirectoryTests(unittest.TestCase):
    def test_windows_existing_system_fonts_are_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            fonts = Path(tmp) / "Fonts"
            fonts.mkdir()
            env = {"WINDIR": tmp}
            self.assertEqual(configure_font_directory(environment=env, platform_name="win32"), fonts)
            self.assertEqual(env["QT_QPA_FONTDIR"], str(fonts))

    def test_explicit_override_and_non_windows_are_untouched(self):
        env = {"WINDIR": "C:/Windows", "QT_QPA_FONTDIR": "custom-fonts"}
        self.assertIsNone(configure_font_directory(environment=env, platform_name="win32"))
        self.assertEqual(env["QT_QPA_FONTDIR"], "custom-fonts")
        env = {"WINDIR": "C:/Windows"}
        self.assertIsNone(configure_font_directory(environment=env, platform_name="linux"))
        self.assertNotIn("QT_QPA_FONTDIR", env)

    def test_invalid_windows_font_location_is_not_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"SystemRoot": tmp}
            self.assertIsNone(configure_font_directory(environment=env, platform_name="win32"))
            self.assertNotIn("QT_QPA_FONTDIR", env)


if __name__ == "__main__":
    unittest.main()

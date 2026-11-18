"""Portable Qt startup configuration (no bundled fonts or hardcoded user paths)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import MutableMapping


def configure_font_directory(*, environment: MutableMapping[str, str] | None = None,
                             platform_name: str | None = None) -> Path | None:
    """Point Qt's fallback font provider at the real Windows font directory.

    Must be called BEFORE the first QApplication is constructed. Do not touch
    explicit QT_QPA_FONTDIR overrides or Linux/macOS systems.
    """
    env = os.environ if environment is None else environment
    platform = sys.platform if platform_name is None else platform_name
    if platform != "win32" or env.get("QT_QPA_FONTDIR"):
        return None
    windows_root = env.get("WINDIR") or env.get("SystemRoot")
    if not windows_root:
        return None
    font_dir = Path(windows_root) / "Fonts"
    if font_dir.is_dir():
        env["QT_QPA_FONTDIR"] = str(font_dir)
        return font_dir
    return None

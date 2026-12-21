"""Per-user Windows Apps registration, never a generic uninstall command."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

BASE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def key_name(root: Path) -> str:
    identity = hashlib.sha256(str(root.resolve()).lower().encode("utf-8")).hexdigest()[:24]
    return "ImageDatasetManager-" + identity


def register(root: Path, version: str) -> None:
    if os.name != "nt":
        return
    import winreg

    root = root.resolve(strict=True)
    if "%" in str(root):
        raise ValueError("Unsupported registry launcher path")
    command = root / "uninstall.cmd"
    if not command.is_file() or command.is_symlink():
        raise ValueError("Missing safe uninstall launcher")
    key = BASE + "\\" + key_name(root)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as existing:
            if winreg.QueryValueEx(existing, "InstallLocation")[0] != str(root):
                raise ValueError("Foreign registration")
    except FileNotFoundError:
        # Missing key is permitted; a partially formed key is checked below.
        pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as handle:
        try:
            current = winreg.QueryValueEx(handle, "InstallLocation")[0]
        except FileNotFoundError:
            current = None
        if current is not None and current != str(root):
            raise ValueError("Foreign registration")
        values = {"DisplayName": "Image Dataset Manager", "DisplayVersion": version,
                  "Publisher": "Image Dataset Manager", "InstallLocation": str(root),
                  "UninstallString": '"' + str(Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe")
                  + '" /d /c ""' + str(command) + '""'}
        for name, value in values.items():
            winreg.SetValueEx(handle, name, 0, winreg.REG_SZ, value)
        for name in ("NoModify", "NoRepair"):
            winreg.SetValueEx(handle, name, 0, winreg.REG_DWORD, 1)

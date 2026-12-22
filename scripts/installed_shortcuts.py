"""Explicit, current-user Windows shortcuts. Existing foreign links are preserved."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import subprocess

from installed_components import client_mode

ICON = Path(__file__).resolve().parents[1] / "installer/idm.ico"

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$root = $env:IDM_SHORTCUT_ROOT
$shell = New-Object -ComObject WScript.Shell
$programs = $shell.SpecialFolders.Item('Programs')
$desktop = $shell.SpecialFolders.Item('Desktop')
if (-not $programs -or -not $desktop) { throw 'Shell folders unavailable' }
$entries = @(
    @{ Folder=$programs; Name='Image Dataset Manager - Web.lnk'; Target='start_web.cmd' },
    @{ Folder=$programs; Name='Image Dataset Manager - Desktop.lnk'; Target='start_desktop.cmd' },
    @{ Folder=$programs; Name='Image Dataset Manager - Both.lnk'; Target='start_both.cmd' },
    @{ Folder=$programs; Name='Image Dataset Manager - Stop.lnk'; Target='stop.cmd' },
    @{ Folder=$desktop; Name='Image Dataset Manager - Web.lnk'; Target='start_web.cmd' },
    @{ Folder=$desktop; Name='Image Dataset Manager - Desktop.lnk'; Target='start_desktop.cmd' },
    @{ Folder=$desktop; Name='Image Dataset Manager.lnk'; Target='start_both.cmd' }
)
if ($env:IDM_SHORTCUT_CLIENTS -eq 'web') {
    $entries = @(
        @{ Folder=$programs; Name='Image Dataset Manager - Web.lnk'; Target='start_web.cmd' },
        @{ Folder=$programs; Name='Image Dataset Manager - Stop.lnk'; Target='stop.cmd' },
        @{ Folder=$desktop; Name='Image Dataset Manager - Web.lnk'; Target='start_web.cmd' }
    )
}
# Validate every target and existing link before creating any new shortcuts.
foreach ($entry in $entries) {
    $target = Join-Path $root $entry.Target
    $link = Join-Path $entry.Folder $entry.Name
    if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw 'Launcher missing' }
    if (-not (Test-Path -LiteralPath $entry.Folder -PathType Container)) { throw 'Shell folder missing' }
    if (Test-Path -LiteralPath $link) {
        $item = Get-Item -LiteralPath $link -Force
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Shortcut destination unsafe'
        }
        $existing = $shell.CreateShortcut($link)
        if ($existing.TargetPath -ne $target -or $existing.Arguments -ne '' -or
            $existing.WorkingDirectory -ne $root) {
            throw 'Shortcut name already used by another installation'
        }
    }
}
foreach ($entry in $entries) {
    $link = Join-Path $entry.Folder $entry.Name
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = Join-Path $root $entry.Target
    $shortcut.WorkingDirectory = $root
    $shortcut.IconLocation = $env:IDM_SHORTCUT_ICON + ',0'
    $shortcut.Description = switch ($entry.Target) {
        'start_web.cmd' { 'Image Dataset Manager - Web (browser)' }
        'start_desktop.cmd' { 'Image Dataset Manager - Desktop (PySide6)' }
        'start_both.cmd' { 'Image Dataset Manager - Web + Desktop' }
        'stop.cmd' { 'Image Dataset Manager - Stop server' }
    }
    $shortcut.Save()
}
"""


def create_shortcuts(root: Path, clients: str = "both") -> None:
    if os.name != "nt":
        raise RuntimeError("Windows shortcuts require Windows")
    root = root.resolve(strict=True)
    names = ("start_web.cmd", "stop.cmd")
    if client_mode(clients) == "both":
        names += ("start_desktop.cmd", "start_both.cmd")
    for name in names:
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("Installed launcher missing or unsafe")
    if not ICON.is_file() or ICON.resolve() != ICON:
        raise RuntimeError("Application icon missing or redirected")
    env = os.environ.copy()
    env["IDM_SHORTCUT_ICON"] = str(ICON)
    env["IDM_SHORTCUT_ROOT"] = str(root)
    env["IDM_SHORTCUT_CLIENTS"] = clients
    # PowerShell is an internal Windows API bridge; the user invokes a CMD
    # from Explorer or Git Bash. Paths are data, never interpolated commands.
    encoded = base64.b64encode(SCRIPT.encode("utf-16-le")).decode("ascii")
    subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
                    "-EncodedCommand", encoded], env=env, check=True,
                   timeout=30, capture_output=True)

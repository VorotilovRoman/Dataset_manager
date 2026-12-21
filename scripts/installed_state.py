"""Versioned installation receipt and ownership of separately located state.

Format 1 retains the historical root/state layout. Format 2 names a new
absolute, separately protected directory and binds it to the code root.
No links, relocation, or adoption of preexisting data are supported here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path, PureWindowsPath
import re

OWNER = "installation-owner.json"
STATE_ID = re.compile(r"[a-f0-9]{32}")
MAX_STATE_PATH = 110


def external_path(root: Path, state: Path) -> Path:
    if not state.is_absolute() or state.is_symlink() or state.resolve() != state:
        raise ValueError("Data directory must be an ordinary absolute path")
    if state == root or state.is_relative_to(root) or root.is_relative_to(state):
        raise ValueError("Code and separate data directories must not overlap")
    if os.name == "nt" and (not state.drive or state.drive.startswith("\\\\")):
        raise ValueError("Choose a local drive for the data directory")
    if len(str(state).encode("utf-16-le")) // 2 > MAX_STATE_PATH:
        raise ValueError("Data directory too long; choose a shorter path")
    for part in state.parts[1:]:
        if (part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
                or any(ord(c) < 32 or c in '%!&|<>^"?:*' for c in part)):
            raise ValueError("Unsafe data directory component")
    return state


def planned_state(root: Path, requested: Path | None) -> Path:
    if requested is None:
        return root / "state"
    state = requested.absolute()
    if state == root / "state":
        return state
    external_path(root, state)
    if state.exists() or state.is_symlink():
        raise ValueError("Choose a new data directory; existing data is not adopted")
    if not state.parent.is_dir():
        raise ValueError("Parent of the separate data directory must already exist")
    return state


def owner_document(root: Path, identity: str) -> dict:
    if not STATE_ID.fullmatch(identity):
        raise ValueError("Invalid data owner identity")
    return {"format": 1, "code_root": str(root), "state_id": identity}


def resolve_state(root: Path, receipt: dict, *, require_env: bool = True) -> Path:
    if receipt.get("format") == 1 and receipt.get("state") == "state":
        state = root / "state"
        if not require_env:
            return state  # Legacy dispatcher validates only the version manifest.
    elif receipt.get("format") == 2 and isinstance(receipt.get("state"), str):
        state = external_path(root, Path(receipt["state"]))
        identity = receipt.get("state_id")
        if not isinstance(identity, str) or not STATE_ID.fullmatch(identity):
            raise ValueError("Invalid separate data identity")
        marker = state / OWNER
        if not marker.is_file() or marker.resolve(strict=True) != marker:
            raise ValueError("Missing or redirected data ownership marker")
        actual = json.loads(marker.read_text(encoding="utf-8"))
        if actual != owner_document(root, identity):
            raise ValueError("Data directory belongs to another installation")
    else:
        raise ValueError("Invalid installation receipt state format")
    if (not state.is_dir() or state.resolve(strict=True) != state
            or not (state / ".env").is_file()
            or (state / ".env").resolve(strict=True) != state / ".env"):
        raise ValueError("Missing or redirected installation state")
    return state


def deactivation_marker(root: Path, state: Path, receipt: dict) -> Path:
    # Format 2 may be on a different volume. Rename the receipt on its own
    # volume, never across drives. The external owner marker/data stay intact.
    return (root if receipt.get("format") == 2 else state) / "uninstalled.json"

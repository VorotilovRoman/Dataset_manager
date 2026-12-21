"""Verify an offline Setup payload before invoking the common installation core.

A payload manifest detects corruption, not publisher authenticity. The builder
must obtain runtime and application artifacts from trusted sources.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

MANIFEST = "bundle-manifest.json"
SHA256 = re.compile(r"[a-f0-9]{64}")
BOOTSTRAP_FILES = (
    "install_windows.py", "release_idm.py", "audit_git_history.py",
    "installed_profiles.py", "installed_permissions.py", "installed_registration.py", "installed_sqlite_backup.py", "setup_bundle.py",
    "bootstrap_setup.py", "installed_state.py", "installed_components.py",
)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_name(name: str) -> None:
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or path.as_posix() != name
            or any(part in {".", ".."} or part.endswith((" ", "."))
                   or PureWindowsPath(part).is_reserved()
                   or any(ord(c) < 32 or c in '<>:"|?*\\' for c in part)
                   for part in path.parts)):
        raise ValueError("Unsafe bundle path")


def inventory(root: Path) -> dict[str, str]:
    root = root.resolve(strict=True)
    result = {}
    seen = set()
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        safe_name(name)
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("Bundle contains a redirected path")
        if name.casefold() in seen:
            raise ValueError("Case-insensitive bundle path collision")
        seen.add(name.casefold())
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError("Unsupported bundle entry")
        if name != MANIFEST:
            result[name] = digest(path)
    return result


def write_manifest(root: Path, archive: str, commit: str) -> None:
    safe_name(archive)
    if "/" in archive or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Invalid release identity")
    doc = {"format": 1, "archive": archive, "commit": commit, "files": inventory(root)}
    with (root / MANIFEST).open("x", encoding="utf-8") as stream:
        json.dump(doc, stream, indent=2, sort_keys=True)


def verify_bundle(root: Path) -> dict:
    root = root.resolve(strict=True)
    path = root / MANIFEST
    if path.is_symlink() or path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("Unsafe bundle manifest")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or set(doc) != {"format", "archive", "commit", "files"} or doc["format"] != 1:
        raise ValueError("Invalid bundle manifest")
    archive = doc["archive"]
    if (not isinstance(archive, str) or "/" in archive or not archive.endswith(".zip")
            or not isinstance(doc["commit"], str) or not re.fullmatch(r"[a-f0-9]{40}", doc["commit"])):
        raise ValueError("Invalid bundle release identity")
    safe_name(archive)
    expected = doc["files"]
    if not isinstance(expected, dict) or any(not isinstance(v, str) or not SHA256.fullmatch(v)
                                             for v in expected.values()):
        raise ValueError("Invalid bundle hashes")
    required = {"runtime/python.exe", "release/" + archive, "release/" + archive + ".sha256"}
    required.update("bootstrap/" + name for name in BOOTSTRAP_FILES)
    if not required <= expected.keys() or not any(k.startswith("wheels/") and k.endswith(".whl") for k in expected):
        raise ValueError("Incomplete offline payload")
    if expected != inventory(root):
        raise ValueError("Offline payload integrity mismatch")
    return doc

"""Deactivate an installation before external removal of its code.

No storage provider is contacted. State, backups, configuration and unknown
root entries are retained. The caller holds the installed command lock.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from idm_lifecycle import exclusive, bind_listener, LifecycleError


def deactivate(app: Path, state: Path, runtime: Path) -> None:
    root = app.parents[1]
    receipt = root / "installation.json"
    marker = state / "uninstalled.json"
    with exclusive(runtime / "installed-backend.lock"):
        with exclusive(runtime / "storage-maintenance.lock"):
            with bind_listener():
                if receipt.is_symlink() or marker.is_symlink() or marker.exists():
                    raise LifecycleError("Invalid deactivation state")
                doc = json.loads(receipt.read_text(encoding="utf-8"))
                manifest = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
                if (doc.get("format") != 1 or doc.get("state") != "state"
                        or doc.get("version") != app.name or doc.get("commit") != manifest.get("commit")
                        or state != root / "state" or app.resolve(strict=True) != app):
                    raise LifecycleError("Installation identity mismatch")
                # Atomic move disables all normal dispatchers; the receipt
                # stays with the retained data for diagnosis/recovery.
                os.replace(receipt, marker)

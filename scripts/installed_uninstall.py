"""Deactivate an installation before external removal of its code.

No storage provider is contacted. State, backups, configuration and unknown
root entries are retained. The caller holds the installed command lock.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from idm_lifecycle import exclusive, bind_listener, LifecycleError
from installed_state import deactivation_marker, resolve_state


def deactivate(app: Path, state: Path, runtime: Path, *, fallback=False) -> None:
    root = app.parents[1]
    receipt = root / "installation.json"
    with exclusive(runtime / "installed-backend.lock"):
        with exclusive(runtime / "storage-maintenance.lock"):
            from installed_maintenance import maintenance_listener

            with (maintenance_listener(runtime) if fallback else bind_listener()):
                if receipt.is_symlink():
                    raise LifecycleError("Invalid deactivation state")
                doc = json.loads(receipt.read_text(encoding="utf-8"))
                marker = deactivation_marker(root, state, doc)
                if marker.is_symlink() or marker.exists():
                    raise LifecycleError("Invalid deactivation state")
                manifest = json.loads((app / "manifest.json").read_text(encoding="utf-8"))
                if (doc.get("version") != app.name or doc.get("commit") != manifest.get("commit")
                        or state != resolve_state(root, doc) or app.resolve(strict=True) != app):
                    raise LifecycleError("Installation identity mismatch")
                # Atomic move disables all normal dispatchers; the receipt
                # stays with the retained data for diagnosis/recovery.
                os.replace(receipt, marker)

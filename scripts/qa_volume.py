"""Opt-in placement of new Windows QA runs. Never move a previous run."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile

from installed_permissions import protect_state
from qa_retention import MIN_FREE_GIB, disk_space, require_space


def fixed_ntfs_roots():
    import ctypes

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    for drive in os.listdrives():
        root = Path(drive)
        if api.GetDriveTypeW(drive) != 3:  # DRIVE_FIXED only
            continue
        target = ctypes.create_unicode_buffer(4096)
        if not api.QueryDosDeviceW(root.drive, target, len(target)):
            continue
        if not target.value.startswith("\\Device\\HarddiskVolume"):  # exclude SUBST and mapped paths
            continue
        fs = ctypes.create_unicode_buffer(64)
        if api.GetVolumeInformationW(drive, None, 0, None, None, None, fs, len(fs)) and fs.value == "NTFS":
            yield root


def new_workspace(roots):
    candidates = []
    for root in roots:
        try:
            free = disk_space({"drive": root})["drive"]
        except (OSError, ValueError, RuntimeError):
            continue
        print(f"QA fixed NTFS {root.drive}: {free:.2f} GiB free", flush=True)
        if free >= MIN_FREE_GIB:
            candidates.append((free, root))
    for _, root in sorted(candidates, reverse=True):
        try:
            # No adoption of an existing directory, even one with a familiar name.
            private = Path(tempfile.mkdtemp(prefix="IDMQ-", dir=root))
            protect_state(private)  # includes the native DACL audit
            (private / "Temp").mkdir()
            return private
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            print(f"QA volume {root.drive} unavailable: {type(exc).__name__}", flush=True)
    raise ValueError(f"No writable private fixed NTFS location with at least {MIN_FREE_GIB} GiB free")


def relocate(args):
    # Runs only inside the dedicated distribution runner process, after Git
    # identity checks and before Docker. The user profile itself is unchanged.
    private = new_workspace(fixed_ntfs_roots())
    temp = private / "Temp"
    fixtures = private / "IQ"
    print(f"QA isolated directory: {private}", flush=True)
    print("Docker Desktop storage remains on its original volume.", flush=True)
    free = require_space({"qa": private / "IDM-QA", "localappdata": private,
                          "fixtures": fixtures, "temp": temp})
    os.environ.update(LOCALAPPDATA=str(private), TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    tempfile.tempdir = str(temp)
    args.windows_test_root = fixtures
    return free

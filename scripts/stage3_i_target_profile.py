"""Fail-closed read-only hardware preflight for Stage 3 NFR-05.

Checks an ACTUAL Windows test host (not affinity on a larger computer).
4 logical CPUs, roughly 8 GiB physical RAM and verifiable SSD backing of
the system-temp drive are needed before the target-profile workload.
This does not measure provider or total-system peaks, and a passing
preflight alone is NEVER 4vCPU/8GiB/SSD NFR certification.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

GIB = 1024 ** 3


def evaluate_profile(cpu_count: int | None, ram_bytes: int | None,
                     drive_type: str | None) -> dict:
    """Exact host CPU gate; bounded physical RAM and proven disk type."""
    cpu_ok = type(cpu_count) is int and cpu_count == 4
    memory_ok = (type(ram_bytes) is int
                 and 7 * GIB <= ram_bytes <= 9 * GIB)
    ssd_ok = isinstance(drive_type, str) and drive_type.strip().upper() == "SSD"
    return {
        "cpu_count": cpu_count,
        "physical_ram_bytes": ram_bytes,
        "temp_drive_media_type": drive_type,
        "cpu_exactly_4": cpu_ok,
        "ram_7_to_9_gib": memory_ok,
        "temp_drive_proven_ssd": ssd_ok,
        "host_profile_pass": cpu_ok and memory_ok and ssd_ok,
        "full_nfr_attested": False,
        "note": ("Host-only hardware preflight; does not measure whole-system "
                 "peak or enforce Docker memory/cgroup limits."),
    }


def windows_physical_memory() -> int:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wintypes.DWORD),
            ("dwMemoryLoad", wintypes.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]
    data = MEMORYSTATUSEX()
    data.dwLength = ctypes.sizeof(data)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel.GlobalMemoryStatusEx(ctypes.byref(data)):
        raise OSError(ctypes.get_last_error(), "GlobalMemoryStatusEx failed")
    return int(data.ullTotalPhys)


def windows_temp_drive_ssd() -> str | None:
    """Inspect OS-reported physical disk for the actual temporary drive.

    Ambiguous storage-pool, virtual or unknown media must fail closed.
    """
    root = Path(tempfile.gettempdir()).resolve()
    if not root.drive or not root.drive[0].isalpha():
        return None
    drive = root.drive[0].upper()
    command = (
        "$ErrorActionPreference='Stop';"
        "$disk=Get-Partition -DriveLetter '" + drive + "' | Get-Disk;"
        "if(@($disk).Count -ne 1){throw 'Ambiguous backing disk'};"
        "$physical=@(Get-PhysicalDisk | Where-Object "
        "{[string]$_.DeviceId -eq [string]$disk.Number});"
        "if($physical.Count -ne 1){throw 'Unmapped physical disk'};"
        "[string]$physical[0].MediaType"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, timeout=25, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode:
        return None
    result = proc.stdout.strip().upper()
    return result if result in ("SSD", "HDD", "SCM", "UNSPECIFIED") else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-target-host", action="store_true",
                        help="Exit nonzero unless all three host facts pass")
    args = parser.parse_args(argv)
    if platform.system() != "Windows":
        evidence = evaluate_profile(None, None, None)
        evidence["reason"] = "This read-only host proof supports Windows only"
    else:
        try:
            ram = windows_physical_memory()
        except OSError:
            ram = None
        evidence = evaluate_profile(os.cpu_count(), ram, windows_temp_drive_ssd())
    evidence["platform"] = platform.platform()
    evidence["temporary_directory"] = tempfile.gettempdir()
    print("[STAGE3 TARGET HOST] " + json.dumps(evidence, ensure_ascii=False),
          flush=True)
    if args.require_target_host and not evidence["host_profile_pass"]:
        print("[STAGE3 TARGET FAIL] Not a verified 4 logical CPU / 8GiB / SSD host",
              file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

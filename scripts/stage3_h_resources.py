"""Standard-library, per-process Stage 3-H resource measurements.

These are measurements of a single uvicorn child, NOT total host memory or
the RSS of other services. Windows uses PSAPI peak working-set; Linux uses
/proc/<pid>/status VmHWM. Return None on unsupported platforms or permission
errors; do not invent resource figures or treat missing data as zero.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _windows_process_counters(pid: int) -> dict[str, float | int] | None:
    import ctypes
    from ctypes import wintypes

    class MemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    class FileTime(ctypes.Structure):
        _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    psapi.GetProcessMemoryInfo.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD,
    )
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    kernel32.GetProcessTimes.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(FileTime), ctypes.POINTER(FileTime),
        ctypes.POINTER(FileTime), ctypes.POINTER(FileTime),
    )
    kernel32.GetProcessTimes.restype = wintypes.BOOL

    # PROCESS_QUERY_LIMITED_INFORMATION (Win Vista+), child pid only.
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        memory = MemoryCounters()
        memory.cb = ctypes.sizeof(MemoryCounters)
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(memory),
                                           ctypes.sizeof(memory)):
            return None
        created, exited, kernel, user = (FileTime() for _ in range(4))
        if not kernel32.GetProcessTimes(handle, ctypes.byref(created),
                                        ctypes.byref(exited), ctypes.byref(kernel),
                                        ctypes.byref(user)):
            return None

        def seconds(ft: FileTime) -> float:
            return ((int(ft.high) << 32) | int(ft.low)) / 10_000_000

        return {
            "working_set_bytes": int(memory.WorkingSetSize),
            "peak_working_set_bytes": int(memory.PeakWorkingSetSize),
            "cpu_seconds": seconds(kernel) + seconds(user),
        }
    finally:
        kernel32.CloseHandle(handle)


def _linux_process_counters(pid: int) -> dict[str, float | int] | None:
    root = Path("/proc") / str(pid)
    fields = {}
    for line in (root / "status").read_text(encoding="utf-8").splitlines():
        if line.startswith(("VmRSS:", "VmHWM:")):
            key, data = line.split(":", 1)
            fields[key] = int(data.strip().split()[0]) * 1024
    if "VmRSS" not in fields or "VmHWM" not in fields:
        return None
    # /proc/PID/stat fields 14,15 are utime/stime, starting at index 11
    # of the fragment following the last closing ')' of comm.
    stat = (root / "stat").read_text(encoding="utf-8")
    parts = stat[stat.rfind(")") + 1:].split()
    ticks = os.sysconf("SC_CLK_TCK")
    return {
        "working_set_bytes": fields["VmRSS"],
        "peak_working_set_bytes": fields["VmHWM"],
        "cpu_seconds": (int(parts[11]) + int(parts[12])) / ticks,
    }



def python_process_invocation(
    env: dict[str, str],
    *,
    executable: str | None = None,
    base_executable: str | None = None,
    platform_name: str | None = None,
) -> tuple[str, dict[str, str]]:
    """Launch the real Windows interpreter, never the venv redirector PID.

    CPython's Windows multiprocessing uses this same convention: run
    sys._base_executable with __PYVENV_LAUNCHER__=sys.executable so that
    the child retains the virtual environment's sys.prefix/site-packages.
    Otherwise Popen.pid may identify the ~4 MiB idle redirector, making
    peak RSS/CPU appear tiny while the real backend does all the work.

    The helper only changes the private child environment. It does not
    change the parent environment or Python's normal Linux/macOS path.
    """
    current = executable if executable is not None else sys.executable
    base = (base_executable if base_executable is not None else
            getattr(sys, "_base_executable", current))
    platform_value = platform_name if platform_name is not None else sys.platform
    isolated = env.copy()
    if (platform_value == "win32" and base and
            os.path.normcase(os.path.abspath(base)) !=
            os.path.normcase(os.path.abspath(current))):
        if not Path(base).is_file():
            raise RuntimeError("Windows base Python executable is missing")
        isolated["__PYVENV_LAUNCHER__"] = current
        return base, isolated
    return current, isolated


def read_process_resources(pid: int) -> dict[str, float | int] | None:
    """Current RSS, kernel-recorded peak RSS and cumulative CPU time."""
    if pid <= 0:
        return None
    try:
        if sys.platform == "win32":
            return _windows_process_counters(pid)
        if sys.platform.startswith("linux"):
            return _linux_process_counters(pid)
    except (OSError, ValueError, IndexError, TypeError):
        pass
    return None


def sqlite_file_size(db: Path) -> int:
    """Size of *only* this SQLite test DB and its SQLite sidecars."""
    parent = db.parent
    names = (db.name, db.name + "-wal", db.name + "-shm", db.name + "-journal")
    total = 0
    for name in names:
        try:
            total += (parent / name).stat().st_size
        except FileNotFoundError:
            continue
    return total

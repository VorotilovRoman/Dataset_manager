"""Whole-Windows-host sampled resource measurements for isolated Stage 3 loads."""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

from scripts.stage3_i_target_profile import GIB, evaluate_profile, windows_temp_drive_ssd

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 ** 2
INTERVAL = 0.2
PROVIDERS = ("sqlite", "postgres", "s3")


class Memory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
        (name, ctypes.c_ulonglong) for name in
        ("total", "available", "page_total", "page_available",
         "virtual_total", "virtual_available", "extended")
    ]


class Performance(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in
        ("commit_total", "commit_limit", "commit_peak", "physical_total",
         "physical_available", "system_cache", "kernel_total", "kernel_paged",
         "kernel_nonpaged", "page_size")
    ] + [(name, wintypes.DWORD) for name in
         ("handles", "processes", "threads")]


def sample() -> dict:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    perf = Performance()
    perf.cb = ctypes.sizeof(perf)
    idle, kern, user = (wintypes.FILETIME() for _ in range(3))
    kernel.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(Memory)]
    kernel.GetSystemTimes.argtypes = [ctypes.POINTER(wintypes.FILETIME)] * 3
    psapi.GetPerformanceInfo.argtypes = [ctypes.POINTER(Performance), wintypes.DWORD]
    if not (kernel.GlobalMemoryStatusEx(ctypes.byref(memory))
            and kernel.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
            and psapi.GetPerformanceInfo(ctypes.byref(perf), perf.cb)):
        raise OSError(ctypes.get_last_error(), "Windows resource counter failure")

    def ticks(ft):
        return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)

    return {
        "t": time.monotonic(), "ram_total": int(memory.total),
        "ram_available": int(memory.available),
        "commit_bytes": int(perf.commit_total * perf.page_size),
        "commit_limit": int(perf.commit_limit * perf.page_size),
        "handles": int(perf.handles), "processes": int(perf.processes),
        "threads": int(perf.threads),
        "cpu_idle": ticks(idle), "cpu_total": ticks(kern) + ticks(user),
        "temp_free": shutil.disk_usage(tempfile.gettempdir()).free,
        "repo_free": shutil.disk_usage(ROOT).free,
    }


def summarize(samples: list[dict]) -> dict:
    if len(samples) < 2:
        raise ValueError("Insufficient resource samples")
    cpu = []
    for a, b in zip(samples, samples[1:]):
        dt = b["cpu_total"] - a["cpu_total"]
        idle = b["cpu_idle"] - a["cpu_idle"]
        if dt <= 0 or not 0 <= idle <= dt or b["t"] <= a["t"]:
            raise ValueError("Invalid CPU or monotonic counters")
        cpu.append(100 * (dt - idle) / dt)
    first = samples[0]
    for s in samples:
        if (s["ram_total"] != first["ram_total"] or
                not 0 <= s["ram_available"] <= s["ram_total"] or
                not 0 <= s["commit_bytes"] <= s["commit_limit"] or
                min(s["handles"], s["processes"], s["threads"],
                    s["temp_free"], s["repo_free"]) < 0):
            raise ValueError("Invalid host memory or resource counters")
    total_ticks = samples[-1]["cpu_total"] - first["cpu_total"]
    idle_ticks = samples[-1]["cpu_idle"] - first["cpu_idle"]
    used = [s["ram_total"] - s["ram_available"] for s in samples]
    return {
        "samples": len(samples),
        "duration_seconds": samples[-1]["t"] - first["t"],
        "max_sample_gap_seconds": max(b["t"] - a["t"] for a, b in zip(samples, samples[1:])),
        "cpu_peak_sample_percent": max(cpu),
        "cpu_weighted_mean_percent": 100 * (total_ticks - idle_ticks) / total_ticks,
        "ram_total_bytes": first["ram_total"],
        "ram_baseline_used_bytes": used[0],
        "ram_peak_used_bytes": max(used),
        "ram_peak_above_baseline_bytes": max(used) - used[0],
        "ram_min_available_bytes": min(s["ram_available"] for s in samples),
        "commit_peak_sample_bytes": max(s["commit_bytes"] for s in samples),
        "commit_min_headroom_bytes": min(s["commit_limit"] - s["commit_bytes"] for s in samples),
        **{key + "_peak": max(s[key] for s in samples)
           for key in ("handles", "processes", "threads")},
        **{key + "_min_bytes": min(s[key] for s in samples)
           for key in ("temp_free", "repo_free")},
        "temp_max_drop_bytes": first["temp_free"] - min(s["temp_free"] for s in samples),
    }


def capture(command: list[str], *, read=sample, interval=INTERVAL) -> dict:
    samples = [read()]
    child = subprocess.Popen(command, cwd=ROOT)
    errors = []
    # On counter failure let the existing isolated runner finish its own cleanup.
    # Do not kill the launcher, which could orphan a backend/container.
    while child.poll() is None:
        time.sleep(interval)
        try:
            samples.append(read())
        except (OSError, ValueError) as exc:
            errors.append(type(exc).__name__)
    rc = child.wait()
    try:
        time.sleep(interval)
        samples.append(read())
    except (OSError, ValueError) as exc:
        errors.append(type(exc).__name__)
    result = {"exit_code": rc, "sampling_errors": errors, "metrics": None}
    try:
        result["metrics"] = summarize(samples)
    except ValueError as exc:
        errors.append(str(exc))
    result["pass"] = rc == 0 and not errors and result["metrics"] is not None
    return result


def checked(*args: str) -> str:
    return subprocess.check_output(args, cwd=ROOT, text=True, timeout=30).strip()


def docker_evidence() -> dict:
    # Do not measure a remote Docker engine as though its usage were local.
    context = checked("docker", "context", "show")
    endpoint = os.environ.get("DOCKER_HOST") or checked(
        "docker", "context", "inspect", context, "--format",
        "{{.Endpoints.docker.Host}}")
    if not endpoint.lower().startswith("npipe://"):
        raise RuntimeError("Local Windows Docker named-pipe engine required")
    info = json.loads(checked("docker", "info", "--format", "{{json .}}"))
    if info.get("OSType") != "linux":
        raise RuntimeError("Docker Linux engine required")
    cpu, ram = info.get("NCPU"), info.get("MemTotal")
    if type(cpu) is not int or cpu <= 0 or type(ram) is not int or ram <= 0:
        raise RuntimeError("Docker capacity counters unavailable")
    return {"context": context, "logical_cpu": cpu, "ram_bytes": ram,
            "scope": "local engine reported capacity, not per-container hard limits"}


def workload_commands(full: bool, directory: Path):
    for provider in PROVIDERS:
        for kind in ("parallel", "catalog"):
            module = ("run_stage3_i_parallel_nfr" if kind == "parallel" else
                      "run_stage3_load" if provider == "sqlite" else
                      "run_stage3_h_provider_load")
            path = directory / f"{provider}-{kind}.json"
            cmd = ([sys.executable, "-m", "scripts." + module]
                   if kind == "parallel" else
                   [sys.executable, str(ROOT / "scripts" / (module + ".py"))])
            if kind == "parallel" or provider != "sqlite":
                cmd += ["--provider", provider]
            if full:
                cmd.append("--full")
            cmd += ["--report-json", str(path)]
            yield provider, kind, path, cmd


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, choices=("current", "target"))
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if platform.system() != "Windows":
        print("[RESOURCE FAIL] Native Windows host required")
        return 1
    if args.self_test:
        # Known allocation retained for several sample periods. Do not assert
        # host RAM delta: unrelated host processes can release memory concurrently.
        result = capture([sys.executable, "-c",
                          "import time; x=bytearray(64*1024**2); "
                          "x[::4096]=b'x'*len(x[::4096]); time.sleep(2)"])
        print(json.dumps(result, indent=2))
        return 0 if result["pass"] and result["metrics"]["samples"] >= 5 else 1

    try:
        sha = checked("git", "rev-parse", "HEAD")
        if checked("git", "status", "--porcelain"):
            raise RuntimeError("Clean worktree required")
        first = sample()
        # Windows GetSystemTimes covers only the calling processor group on
        # hosts with >64 logical CPUs. Fail rather than label partial CPU as total.
        count = os.cpu_count()
        if count is None or count > 64:
            raise RuntimeError("Whole-host CPU sampling supports 1..64 logical CPUs")
        profile = evaluate_profile(count, first["ram_total"], windows_temp_drive_ssd())
        docker = docker_evidence()
        if args.profile == "target":
            if not profile["host_profile_pass"] or first["ram_total"] > 8 * GIB:
                raise RuntimeError("Target requires 4 logical CPUs, 7..8 GiB visible RAM, SSD")
            if docker["logical_cpu"] > 4 or docker["ram_bytes"] > 8 * GIB:
                raise RuntimeError("Docker engine exceeds target capacity")
        directory = Path(tempfile.mkdtemp(prefix="idm-stage3-resource-"))
        report = {"git_sha": sha, "mode": args.profile, "full": args.full,
                  "host": profile, "docker": docker, "sample_interval_seconds": INTERVAL,
                  "scope": "Windows host including unrelated processes and local Docker VM",
                  "limitations": "Sampled peaks, not exact instantaneous maxima; free space "
                                 "is host temp/repo only, not Docker virtual disk; "
                                 "SSD proof covers temp drive only; no hard cgroup proof.",
                  "target_certified": False, "runs": []}
        output = directory / "summary.json"
        print("[RESOURCE REPORT]", output, flush=True)
        for provider, kind, path, command in workload_commands(args.full, directory):
            print(f"[RESOURCE START] {provider} {kind}", flush=True)
            result = capture(command)
            result.update(provider=provider, workload=kind)
            try:
                result["workload_report"] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                result["pass"] = False
                result["workload_report"] = None
            report["runs"].append(result)
            report["pass"] = False
            output.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print("[RESOURCE RESULT]", json.dumps(result["metrics"]), flush=True)
        report["pass"] = (len(report["runs"]) == 6 and
                          all(r["pass"] for r in report["runs"]) and
                          checked("git", "rev-parse", "HEAD") == sha and
                          not checked("git", "status", "--porcelain"))
        output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("[RESOURCE FINAL]", "PASS" if report["pass"] else "FAIL", output)
        return 0 if report["pass"] else 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print("[RESOURCE FAIL]", type(exc).__name__, str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

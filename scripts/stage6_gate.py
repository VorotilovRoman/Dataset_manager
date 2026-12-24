"""Reusable test-gate logging and exact evidence checks. No application imports."""
from __future__ import annotations

import json
import os
import platform
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def utc():
    return datetime.now(UTC).isoformat()


def redactor(env):
    # Known environment values plus common credential forms. This is a
    # defense-in-depth filter, not a general-purpose secret scanner.
    values = sorted({str(v) for k, v in env.items()
                     if re.search(r"TOKEN|PASSWORD|SECRET|ACCESS_KEY|MINIO_ACCESS", k, re.IGNORECASE)
                     and len(str(v)) >= 4}, key=len, reverse=True)
    def clean(line):
        for value in values:
            line = line.replace(value, "[REDACTED]")
        line = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^/\s@]+@", r"\1[REDACTED]@", line)
        line = re.sub(r"(?i)(Bearer\s+)[^\s\"',;]+", r"\1[REDACTED]", line)
        line = re.sub(r"(?i)((?:[A-Z0-9_]*(?:TOKEN|PASSWORD|SECRET|ACCESS_KEY|MINIO_ACCESS))\s*['\"]?\s*[:=]\s*['\"]?)[^\s'\",;]+",
                      r"\1[REDACTED]", line)
        return line
    return clean


def junit_issues(path, required):
    """Report multiplicity as well as failures without exposing test payloads."""
    try:
        cases = list(ET.parse(path).iter("testcase"))
    except (OSError, ET.ParseError) as exc:
        return {"unreadable": type(exc).__name__}
    actual = Counter(case.get("name", "<unnamed>") for case in cases)
    expected = Counter(required)
    failed = [case.get("name", "<unnamed>") for case in cases
              if any(child.tag in {"failure", "error", "skipped"} for child in case)]
    return {key: values for key, values in (
        ("missing", list((expected - actual).elements())),
        ("unexpected", list((actual - expected).elements())),
        ("not_passed", failed),
    ) if values}


def exact_junit(path, required):
    return not junit_issues(path, required)


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                          text=True, encoding="utf-8", timeout=60).stdout.strip()


def guarded_sha(root, expected=None, *, branch="master"):
    if branch != "master":
        raise RuntimeError("unsupported gate branch")
    if git(root, "branch", "--show-current") != branch:
        raise RuntimeError(f"{branch} branch required")
    sha = git(root, "rev-parse", "HEAD")
    if sha != git(root, "rev-parse", "--verify", f"refs/remotes/origin/{branch}"):
        raise RuntimeError(f"sync {branch} with origin/{branch} before gate")
    if expected is not None and sha != expected:
        raise RuntimeError("HEAD changed")
    if git(root, "status", "--porcelain"):
        raise RuntimeError("dirty worktree")
    # This checkout must include the pre-distribution baseline. Comparing
    # against origin/master alone would check an empty diff after sync.
    baseline = "b2831bfa6d9b798be392a026616102b5b0ceed31"
    try:
        git(root, "merge-base", "--is-ancestor", baseline, "HEAD")
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"git merge-base --is-ancestor failed (exit {exc.returncode}), "
                           f"check full history and baseline {baseline}") from exc
    try:
        git(root, "diff", "--check", baseline + "..HEAD")
    except subprocess.CalledProcessError as exc:
        # Never echo source lines from the diff into logs or summary.json.
        locations = re.findall(r"^([^+\r\n][^\r\n]*?:[0-9]+): ", exc.stdout or "", re.MULTILINE)
        detail = f", {len(locations)} issue(s), first at {locations[0]}" if locations else ""
        raise RuntimeError(f"git diff --check {baseline}..HEAD failed (exit {exc.returncode}){detail}") from exc
    return sha


def make_log_dir(root=ROOT):
    temp = Path(tempfile.gettempdir()).resolve()
    if temp.is_relative_to(root.resolve()):
        raise RuntimeError("TEMP must be outside repository")
    return Path(tempfile.mkdtemp(prefix="idm-stage6-", dir=temp))


class Log:
    def __init__(self, path, env):
        self.file = path.open("x", encoding="utf-8", newline="\n")
        self.clean = redactor(env)

    def write(self, line):
        line = self.clean(line.rstrip("\r\n"))
        self.file.write(line + "\n")
        self.file.flush()
        print(line, flush=True)

    def sync(self):
        self.file.flush()
        os.fsync(self.file.fileno())

    def close(self):
        try:
            self.sync()
        finally:
            self.file.close()


def stop_tree(process):
    """Timeout is a failure, not proof of container cleanup."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           capture_output=True, timeout=15, check=False)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if process.poll() is None:
        process.kill()
    process.wait(timeout=15)


def run_command(command, log, *, env, cwd, timeout, marker=None):
    """Merge both streams, retain output on failure and check success marker."""
    started = time.monotonic()
    result = {"exit_code": None, "timed_out": False, "marker_seen": marker is None}
    lines = queue.Queue(maxsize=256)
    read_failed = threading.Event()
    process = None
    try:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                   errors="replace", bufsize=1,
                                   start_new_session=os.name != "nt")
        def pump():
            try:
                for line in process.stdout:
                    lines.put(line)
            except (OSError, ValueError):
                read_failed.set()
            finally:
                lines.put(None)
        thread = threading.Thread(target=pump, daemon=True)
        thread.start()
        while True:
            remaining = timeout - (time.monotonic() - started)
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            try:
                line = lines.get(timeout=min(remaining, 0.2))
            except queue.Empty:
                continue
            if line is None:
                break
            log.write(line)
            if marker is not None and line.strip() == marker:
                result["marker_seen"] = True
        result["exit_code"] = process.wait(timeout=max(0.01, timeout - (time.monotonic()-started)))
    except subprocess.TimeoutExpired:
        result["timed_out"] = True
        log.write("[GATE ERROR] timeout; stopping test process tree; inspect disposable resource cleanup")
    except OSError as exc:
        code = getattr(exc, "winerror", None) or exc.errno
        log.write(f"[GATE ERROR] {Path(command[0]).name} launch/read failed: "
                  f"{type(exc).__name__} (OS error {code})")
    finally:
        if process is not None and (result["timed_out"] or process.poll() is None):
            stop_tree(process)
        if process is not None and result["exit_code"] is None:
            result["exit_code"] = process.poll()
        # On timeout, drain already queued lines without waiting indefinitely.
        while True:
            try:
                line = lines.get_nowait()
            except queue.Empty:
                break
            if line is not None:
                log.write(line)
        log.sync()
    result["seconds"] = round(time.monotonic() - started, 3)
    result["stream_error"] = read_failed.is_set()
    result["passed"] = (result["exit_code"] == 0 and not result["timed_out"]
                        and result["marker_seen"] and not result["stream_error"])
    return result


def run_groups(groups, log, *, env, cwd, execute=run_command):
    """Independent groups continue; dependants are explicitly blocked."""
    outcomes = {}
    for group in groups:
        name = group["name"]
        if any(not outcomes.get(dep, {}).get("passed") for dep in group.get("requires", [])):
            outcomes[name] = {"passed": False, "blocked": True}
            log.write("[GATE BLOCKED] " + name)
            continue
        log.write("[GATE START] " + name)
        result = execute(group["command"], log, env=env, cwd=cwd,
                         timeout=group["timeout"], marker=group.get("marker"))
        if result["passed"] and "junit" in group:
            issues = junit_issues(group["junit"], group["required"])
            if issues:
                result["junit_issues"] = issues
                log.write("[GATE JUNIT] " + json.dumps(issues))
            result["passed"] = not issues
            result["junit_verified"] = result["passed"]
        outcomes[name] = result
        log.write("[GATE " + ("PASS" if result["passed"] else "FAIL") + "] " + name)
    return outcomes


def write_summary(path, data):
    temporary = path.with_suffix(".tmp")
    with temporary.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
    os.replace(temporary, path)


def environment_facts():
    result = {"python": platform.python_version(), "platform": platform.system(),
              "release": platform.release(), "logical_cpu": os.cpu_count(),
              "temp_free_bytes": shutil.disk_usage(tempfile.gettempdir()).free}
    if os.name == "nt":
        # Same native counters used by the accepted Stage3 workload runner.
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from scripts.stage3_i_host_resources import sample
        try:
            result["ram_total_bytes"] = sample()["ram_total"]
        except OSError:
            result["ram_total_bytes"] = None
    return result

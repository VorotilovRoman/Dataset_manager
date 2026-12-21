"""Read-only distribution triage. Never execute anything from the old QA checkout."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys

from distribution_diagnostics import SHA, failures, read_json, log_stage_details, stage_details, failure_hints
from qa_retention import STAMP, redirected
from qa_volume import fixed_ntfs_roots
from run_local_distribution import clean_env, ROOT


def ordinary(path):
    return path.is_dir() and not redirected(path) and path.resolve(strict=True) == path


def find_failed(local, drives):
    def bases():
        yield local
        for drive in drives:
            try:
                for folder in drive.glob("IDMQ-*"):
                    if re.fullmatch(r"IDMQ-[a-z0-9_]{8}", folder.name):
                        yield folder
            except OSError:
                continue

    matches = []
    for base in bases():
        try:
            if not ordinary(base) or not ordinary(base / "IDM-QA"):
                continue
            for run in (base / "IDM-QA").iterdir():
                try:
                    if not STAMP.fullmatch(run.name) or not ordinary(run):
                        continue
                    doc = read_json(run / "summary.json")
                    if (doc.get("complete") is True and doc.get("requested_status") == "FAIL"
                            and doc.get("resumed_from") is None and doc.get("workspace") == str(run)
                            and SHA.fullmatch(doc["commit"]) and doc.get("runner_commit") == doc["commit"]):
                        matches.append(run)
                except (OSError, ValueError, KeyError, TypeError, RuntimeError):
                    continue
        except (OSError, RuntimeError):
            continue
    if not matches:
        raise ValueError("No completed fresh failed QA found")
    return max(matches, key=lambda item: item.name)


def engine_probe(env):
    # Use the current CLI only. Never load binaries, profiles or commands from old runs.
    exe = shutil.which("docker.exe")
    if not exe:
        return "cli-missing"

    def call(*args):
        return subprocess.check_output([exe, *args], env=env, cwd=ROOT, stderr=subprocess.DEVNULL,
                                       timeout=20).decode("utf-8").strip()

    checkpoint = "context-show"
    try:
        context = call("context", "show")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", context):
            return "invalid-context"
        checkpoint = "context-inspect"
        doc = json.loads(call("context", "inspect", context))
        endpoint = doc[0]["Endpoints"]["docker"]["Host"]
        if not re.fullmatch(r"npipe:////\./pipe/[A-Za-z0-9_.-]+", endpoint, re.I):
            return "endpoint-not-local-pipe"
        checkpoint = "engine-os"
        if call("--context", context, "info", "--format", "{{.OSType}}") != "linux":
            return "wrong-engine"
        checkpoint = "engine-id"
        identity = call("--context", context, "info", "--format", "{{.ID}}")
        if not identity or len(identity) > 128 or any(c.isspace() for c in identity):
            return "invalid-engine-id"
        return "local-linux-ready"
    except (OSError, ValueError, subprocess.SubprocessError, IndexError, KeyError, TypeError) as exc:
        return checkpoint + "-" + type(exc).__name__


def probe_port():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1", 8000))
        return "available"
    except OSError as exc:
        return getattr(exc, "winerror", None) or exc.errno or "unavailable"


def setup_markers(run, doc):
    """Check presence only in this run's retained, marked Setup installation."""
    stage = "windows-setup-lifecycle"
    target = Path(doc.get("windows_test_dirs", {}).get(stage, ""))
    base = run.parent.parent / "IQ"
    if (target.name != "i" or target.parent.parent != base
            or not re.fullmatch(r"q[a-z0-9_]{8}", target.parent.name)
            or not all(ordinary(path) for path in (base, target.parent, target))):
        return "unavailable"
    marker = read_json(target.parent / ".idm-qa-fixture.json")
    if marker != {"owner": str(run), "stage": stage}:
        return "unverified"
    markers = {}
    for mode in ("postgres", "s3"):
        registry = target / ("registry-" + mode)
        installation = target / ("setup-" + mode)
        markers[mode] = []
        if ordinary(registry):
            markers[mode].append("registry")
            for token, filename in (("receipt", "provider.json"), ("pending", "pending-profile.json"),
                                    ("published", "profile.json"), ("initialized-dir", "initialization-state")):
                if (registry / filename).exists():
                    markers[mode].append(token)
        if ordinary(installation) and (installation / "installation.json").is_file():
            markers[mode].append("installed")
    markers["offline_upgrade_directory"] = ordinary(target / "offline-upgrade")
    return markers


def summarize(run):
    doc = read_json(run / "summary.json")
    report = {"run": run.name, "source": doc["commit"], "scope": "diagnostic-only", "failures": {}}
    if any(doc["results"].get(name, {}).get("status") in {"FAIL", "ERROR", "TIMEOUT", "BLOCKED"}
           for name in ("backend-regression", "backend-evidence")):
        for entry in failures(run)["failed_stages"]:
            if entry["name"] in ("backend-regression", "backend-evidence"):
                report["failures"][entry.pop("name")] = entry
    for name in ("upstream-minio", "windows-installed-providers", "windows-setup-lifecycle"):
        if doc["results"].get(name, {}).get("status") not in {"FAIL", "ERROR", "TIMEOUT", "BLOCKED"}:
            continue
        log = run / (name + ".log")
        item = report["failures"][name] = {"hints": failure_hints(log)}
        item.update(log_stage_details(log, name))
        item.update(stage_details(run, name, doc["commit"]))
        if name == "windows-setup-lifecycle":
            try:
                item["retained_markers"] = setup_markers(run, doc)
            except (OSError, RuntimeError, TypeError, ValueError):
                item["retained_markers"] = "unavailable"
        error = doc["results"][name].get("summary_error")
        if error in ("FileNotFoundError", "PermissionError", "ValueError", "OSError", "RuntimeError"):
            item["summary_error"] = error
    return report


def main():
    if os.name != "nt":
        raise ValueError("Windows only")
    run = find_failed(Path(os.environ["LOCALAPPDATA"]), fixed_ntfs_roots())
    report = summarize(run)
    report["current_checks"] = {"port_8000": probe_port(), "docker": engine_probe(clean_env(run))}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print("No readable matching QA or malformed evidence: " + type(exc).__name__, file=sys.stderr)
        sys.exit(2)
